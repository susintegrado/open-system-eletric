from pathlib import Path


def test_forecasting_inference_module_compiles_for_application_startup():
    module_path = Path(__file__).parents[1] / "src" / "agents" / "forecasting" / "inference.py"
    source = module_path.read_text(encoding="utf-8")

    compile(source, str(module_path), "exec")


def test_forecasting_package_modules_compile():
    package_dir = Path(__file__).parents[1] / "src" / "agents" / "forecasting"
    for module_path in sorted(package_dir.glob("*.py")):
        compile(module_path.read_text(encoding="utf-8"), str(module_path), "exec")
