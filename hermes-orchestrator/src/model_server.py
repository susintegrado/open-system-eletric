"""
Hermes Orchestrator - Model Server
FastAPI endpoint for ONNX Runtime GPU inference with model registry, A/B testing, and GPU pool management.
"""
import asyncio
import os
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
from pathlib import Path
import structlog
import numpy as np
import onnxruntime as ort
import joblib
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager

from src.config import settings

logger = structlog.get_logger(__name__)


# ========== Request/Response Models ==========

class InferenceRequest(BaseModel):
    model: str = Field(..., description="Model name (patchtst_1h, patchtst_4h, informer_1h, informer_4h, lightgbm_quantile)")
    features: List[List[List[float]]] = Field(..., description="3D array: (batch, seq_len, n_features) or 2D: (batch, n_features)")
    return_quantiles: bool = Field(default=False, description="Return all quantiles for LightGBM")


class InferenceResponse(BaseModel):
    model: str
    predictions: Dict[str, List[List[float]]] = Field(..., description="Output name -> predictions")
    latency_ms: float
    batch_size: int
    timestamp: str


class ModelInfo(BaseModel):
    name: str
    path: str
    providers: List[str]
    input_names: List[str]
    output_names: List[str]
    input_shapes: List[List[int]]
    loaded: bool
    last_used: Optional[str] = None
    usage_count: int = 0


class ModelRegistryResponse(BaseModel):
    models: List[ModelInfo]
    scaler_loaded: bool
    gpu_available: bool
    max_concurrent: int


# ========== Model Server Class ==========

class ModelServer:
    """
    ONNX Model Server with GPU pool management.
    - Concurrent inference limiting via semaphore
    - Model registry with versioning
    - Scaler management
    - A/B testing support
    """
    
    def __init__(self):
        self.model_registry_path = Path(settings.MODEL_REGISTRY_PATH)
        self.scaler_path = Path(settings.SCALER_PATH)
        self.providers = settings.ONNX_PROVIDERS
        self.max_concurrent = settings.MAX_CONCURRENT_INFERENCE
        self.timeout_sec = settings.INFERENCE_TIMEOUT_SEC
        
        self._sessions: Dict[str, ort.InferenceSession] = {}
        self._scaler = None
        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        self._input_names: Dict[str, List[str]] = {}
        self._output_names: Dict[str, List[str]] = {}
        self._input_shapes: Dict[str, List[List[int]]] = {}
        self._model_metadata: Dict[str, Dict] = {}
        self._usage_stats: Dict[str, Dict] = {}
        self._ab_test_weights: Dict[str, float] = {}
        
        # Ensure registry directory exists
        self.model_registry_path.mkdir(parents=True, exist_ok=True)
    
    async def initialize(self):
        """Load all models and scaler."""
        logger.info("model_server_initializing", registry_path=str(self.model_registry_path))
        
        # Load scaler
        if self.scaler_path.exists():
            self._scaler = joblib.load(self.scaler_path)
            logger.info("scaler_loaded", path=str(self.scaler_path))
        else:
            logger.warning("scaler_not_found", path=str(self.scaler_path))
        
        # Load ONNX models
        model_files = {
            "patchtst_1h": "patchtst_1h.onnx",
            "patchtst_4h": "patchtst_4h.onnx",
            "informer_1h": "informer_1h.onnx",
            "informer_4h": "informer_4h.onnx",
        }
        
        for model_name, filename in model_files.items():
            model_path = self.model_registry_path / filename
            if model_path.exists():
                await self._load_model(model_name, model_path)
            else:
                logger.warning("model_not_found", model=model_name, path=str(model_path))
        
        # Load LightGBM quantile models
        lgbm_path = self.model_registry_path / "lightgbm_quantile.pkl"
        if lgbm_path.exists():
            self._lgbm_model = joblib.load(lgbm_path)
            logger.info("lightgbm_loaded", path=str(lgbm_path))
        else:
            self._lgbm_model = None
            logger.warning("lightgbm_not_found", path=str(lgbm_path))
        
        logger.info("model_server_initialized", models=list(self._sessions.keys()), gpu=torch_cuda_available())
    
    async def _load_model(self, name: str, path: Path):
        """Load ONNX model with GPU/CPU providers."""
        try:
            session = ort.InferenceSession(
                str(path),
                providers=self.providers,
            )
            
            self._sessions[name] = session
            self._input_names[name] = [inp.name for inp in session.get_inputs()]
            self._output_names[name] = [out.name for out in session.get_outputs()]
            self._input_shapes[name] = [list(inp.shape) for inp in session.get_inputs()]
            self._model_metadata[name] = {
                "path": str(path),
                "providers": self.providers,
                "loaded_at": datetime.utcnow().isoformat(),
            }
            self._usage_stats[name] = {"count": 0, "total_latency_ms": 0.0, "errors": 0}
            
            logger.info("model_loaded", name=name, providers=self.providers, inputs=self._input_names[name])
        except Exception as e:
            logger.error("model_load_failed", name=name, error=str(e))
            raise
    
    async def predict(self, request: InferenceRequest) -> InferenceResponse:
        """Run inference on a model."""
        if request.model not in self._sessions and request.model != "lightgbm_quantile":
            raise HTTPException(404, f"Model not loaded: {request.model}")
        
        async with self._semaphore:
            start_time = time.time()
            try:
                if request.model == "lightgbm_quantile":
                    result = await self._predict_lightgbm(request.features, request.return_quantiles)
                else:
                    result = await self._predict_onnx(request.model, request.features)
                
                latency_ms = (time.time() - start_time) * 1000
                
                # Update usage stats
                self._usage_stats[request.model]["count"] += 1
                self._usage_stats[request.model]["total_latency_ms"] += latency_ms
                self._usage_stats[request.model]["last_used"] = datetime.utcnow().isoformat()
                
                return InferenceResponse(
                    model=request.model,
                    predictions=result,
                    latency_ms=latency_ms,
                    batch_size=len(request.features),
                    timestamp=datetime.utcnow().isoformat(),
                )
            except Exception as e:
                self._usage_stats[request.model]["errors"] += 1
                logger.error("inference_failed", model=request.model, error=str(e))
                raise HTTPException(500, f"Inference failed: {str(e)}")
    
    async def _predict_onnx(self, model_name: str, features: List[List[List[float]]]) -> Dict[str, List[List[float]]]:
        """Run ONNX model inference."""
        session = self._sessions[model_name]
        input_name = self._input_names[model_name][0]
        
        # Convert to numpy
        features_np = np.array(features, dtype=np.float32)
        
        # Ensure correct shape: (batch, seq_len, features) or (batch, features)
        if features_np.ndim == 2:
            # Add sequence dimension if needed
            expected_shape = self._input_shapes[model_name][0]
            if len(expected_shape) == 3 and expected_shape[1] > 1:
                seq_len = expected_shape[1]
                features_np = np.tile(features_np[:, np.newaxis, :], (1, seq_len, 1))
        
        # Apply scaler if available
        if self._scaler is not None:
            original_shape = features_np.shape
            if features_np.ndim == 3:
                features_np = self._scaler.transform(
                    features_np.reshape(-1, features_np.shape[-1])
                ).reshape(original_shape)
            else:
                features_np = self._scaler.transform(features_np)
        
        # Run inference in thread pool
        loop = asyncio.get_event_loop()
        outputs = await loop.run_in_executor(
            None,
            lambda: session.run(None, {input_name: features_np})
        )
        
        # Process outputs
        output_dict = {}
        for i, out_name in enumerate(self._output_names[model_name]):
            output_dict[out_name] = outputs[i].tolist()
        
        return output_dict
    
    async def _predict_lightgbm(self, features: List[List[List[float]]], return_quantiles: bool) -> Dict[str, List[List[float]]]:
        """Run LightGBM quantile regression inference."""
        if self._lgbm_model is None:
            raise HTTPException(404, "LightGBM model not loaded")
        
        # LightGBM expects 2D: (n_samples, n_features)
        features_np = np.array(features, dtype=np.float32)
        if features_np.ndim == 3:
            # Use last timestep or mean over sequence
            features_np = features_np[:, -1, :]
        
        # Apply scaler if available
        if self._scaler is not None:
            features_np = self._scaler.transform(features_np)
        
        # Predict
        loop = asyncio.get_event_loop()
        predictions = await loop.run_in_executor(
            None,
            lambda: self._lgbm_model.predict(features_np)
        )
        
        # Process quantile outputs
        result = {}
        if predictions.ndim == 1:
            result["p50"] = predictions.tolist()
        else:
            n_quantiles = predictions.shape[1]
            if n_quantiles == 3:
                result["p10"] = predictions[:, 0].tolist()
                result["p50"] = predictions[:, 1].tolist()
                result["p90"] = predictions[:, 2].tolist()
            elif n_quantiles == 5:
                result["p10"] = predictions[:, 0].tolist()
                result["p25"] = predictions[:, 1].tolist()
                result["p50"] = predictions[:, 2].tolist()
                result["p75"] = predictions[:, 3].tolist()
                result["p90"] = predictions[:, 4].tolist()
            else:
                for i in range(n_quantiles):
                    q = (i + 1) / (n_quantiles + 1)
                    result[f"p{int(q*100)}"] = predictions[:, i].tolist()
        
        # Wrap in batch dimension
        result = {k: [v] if not isinstance(v[0], list) else v for k, v in result.items()}
        
        return result
    
    def get_registry(self) -> ModelRegistryResponse:
        """Get model registry status."""
        models = []
        for name in self._sessions.keys():
            meta = self._model_metadata.get(name, {})
            stats = self._usage_stats.get(name, {})
            models.append(ModelInfo(
                name=name,
                path=meta.get("path", ""),
                providers=meta.get("providers", []),
                input_names=self._input_names.get(name, []),
                output_names=self._output_names.get(name, []),
                input_shapes=self._input_shapes.get(name, []),
                loaded=True,
                last_used=stats.get("last_used"),
                usage_count=stats.get("count", 0),
            ))
        
        # Add LightGBM if loaded
        if self._lgbm_model is not None:
            stats = self._usage_stats.get("lightgbm_quantile", {})
            models.append(ModelInfo(
                name="lightgbm_quantile",
                path=str(self.model_registry_path / "lightgbm_quantile.pkl"),
                providers=["CPU"],
                input_names=["features"],
                output_names=["p10", "p50", "p90"],
                input_shapes=[[-1, -1]],
                loaded=True,
                last_used=stats.get("last_used"),
                usage_count=stats.get("count", 0),
            ))
        
        return ModelRegistryResponse(
            models=models,
            scaler_loaded=self._scaler is not None,
            gpu_available=torch_cuda_available(),
            max_concurrent=self.max_concurrent,
        )
    
    def set_ab_test_weights(self, weights: Dict[str, float]):
        """Set A/B test weights for ensemble routing."""
        total = sum(weights.values())
        if total > 0:
            self._ab_test_weights = {k: v/total for k, v in weights.items()}
        logger.info("ab_test_weights_updated", weights=self._ab_test_weights)
    
    def get_ab_test_weights(self) -> Dict[str, float]:
        """Get current A/B test weights."""
        return self._ab_test_weights.copy()


# ========== Utility Functions ==========

def torch_cuda_available() -> bool:
    """Check if CUDA is available for ONNX Runtime."""
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


# ========== FastAPI App ==========

model_server = ModelServer()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("model_server_starting")
    await model_server.initialize()
    logger.info("model_server_started")
    yield
    logger.info("model_server_stopped")


app = FastAPI(
    title="Hermes Model Server",
    description="ONNX Runtime GPU inference server for ONS-SIN ramp forecasting",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "hermes-model-server",
        "models_loaded": len(model_server._sessions) + (1 if model_server._lgbm_model else 0),
        "gpu_available": torch_cuda_available(),
    }


@app.get("/models", response_model=ModelRegistryResponse)
async def list_models():
    """List all loaded models with metadata."""
    return model_server.get_registry()


@app.post("/infer", response_model=InferenceResponse)
async def infer(request: InferenceRequest):
    """Run inference on a model."""
    return await model_server.predict(request)


@app.post("/models/ab-test-weights")
async def set_ab_test_weights(weights: Dict[str, float]):
    """Set A/B test weights for model routing."""
    model_server.set_ab_test_weights(weights)
    return {"weights": model_server.get_ab_test_weights()}


@app.get("/models/ab-test-weights")
async def get_ab_test_weights():
    """Get current A/B test weights."""
    return {"weights": model_server.get_ab_test_weights()}


@app.post("/models/{model_name}/reload")
async def reload_model(model_name: str, background_tasks: BackgroundTasks):
    """Reload a model from disk."""
    if model_name == "lightgbm_quantile":
        path = model_server.model_registry_path / "lightgbm_quantile.pkl"
    else:
        path = model_server.model_registry_path / f"{model_name}.onnx"
    
    if not path.exists():
        raise HTTPException(404, f"Model file not found: {path}")
    
    async def _reload():
        if model_name != "lightgbm_quantile":
            await model_server._load_model(model_name, path)
        else:
            model_server._lgbm_model = joblib.load(path)
            logger.info("lightgbm_reloaded", path=str(path))
    
    background_tasks.add_task(_reload)
    return {"status": "reloading", "model": model_name}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.model_server:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_config=None,
    )