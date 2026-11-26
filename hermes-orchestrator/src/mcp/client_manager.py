"""
Hermes Orchestrator - MCP Client Manager
Manages connections to MCP servers (SQLite, Open-Meteo, Sequential Thinking, etc.)
"""
import asyncio
import logging
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Tool

from src.config import settings

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """Configuration for an MCP server."""
    name: str
    command: str
    args: List[str]
    env: Optional[Dict[str, str]] = None
    enabled: bool = True


@dataclass
class MCPTool:
    """Represents a tool available from an MCP server."""
    name: str
    description: str
    input_schema: Dict[str, Any]
    server_name: str


class MCPClientManager:
    """
    Manages connections to multiple MCP servers.
    Provides a unified interface for Hermes to call tools across all connected MCP servers.
    """
    
    def __init__(self):
        self.sessions: Dict[str, ClientSession] = {}
        self.server_configs: Dict[str, MCPServerConfig] = {}
        self.tools_cache: Dict[str, List[MCPTool]] = {}
        self._exit_stack = AsyncExitStack()
        self._initialized = False
    
    def register_server(self, config: MCPServerConfig) -> None:
        """Register an MCP server configuration."""
        self.server_configs[config.name] = config
        logger.info(f"Registered MCP server: {config.name}")
    
    def get_default_configs(self) -> List[MCPServerConfig]:
        """Get default MCP server configurations for the Hermes project."""
        return [
            # SQLite MCP - Access to jobs.db
            # Pina mcp<2: mcp-server-sqlite usa API do SDK 1.x (list_resources)
            MCPServerConfig(
                name="sqlite",
                command="uvx",
                args=[
                    "--with",
                    "mcp<2",
                    "mcp-server-sqlite",
                    "--db-path",
                    str(settings.db_path)
                ],
                enabled=True
            ),
            # Open-Meteo MCP - Weather data without API key
            # O pacote expõe o executável open_meteo_mcp e espera SDK 1.x (McpError)
            MCPServerConfig(
                name="open-meteo",
                command="uvx",
                args=["--with", "mcp<2", "--from", "open-meteo-mcp", "open_meteo_mcp"],
                enabled=True
            ),
            # Sequential Thinking - Structured reasoning
            MCPServerConfig(
                name="sequential-thinking",
                command="uvx",
                args=["sequential-thinking-mcp"],
                enabled=True
            ),
            # Filesystem/Fetch desabilitados: pacotes não existem no registry PyPI
            # com esses nomes (uvx falha na resolução). Reavaliar se necessário.
        ]
    
    async def initialize(self) -> None:
        """Initialize all enabled MCP server connections."""
        if self._initialized:
            return
        
        configs = self.get_default_configs()
        for config in self.get_default_configs():
            if config.enabled:
                await self._connect_server(config)
        
        self._initialized = True
        logger.info(f"MCP Client Manager initialized with {len(self.sessions)} servers")
    
    async def _connect_server(self, config: MCPServerConfig) -> bool:
        """Connect to a single MCP server."""
        try:
            logger.info(f"Connecting to MCP server: {config.name}")
            
            server_params = StdioServerParameters(
                command=config.command,
                args=config.args,
                env=config.env
            )
            
            # Create stdio transport
            read_stream, write_stream = await self._exit_stack.enter_async_context(
                stdio_client(server_params)
            )
            
            # Create client session
            session = await self._exit_stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            
            # Initialize session
            await session.initialize()
            
            # Store session
            self.sessions[config.name] = session
            
            # Cache tools
            await self._cache_tools(config.name, session)
            
            logger.info(f"Successfully connected to MCP server: {config.name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to MCP server {config.name}: {e}")
            return False
    
    async def _cache_tools(self, server_name: str, session: ClientSession) -> None:
        """Cache tools from an MCP server."""
        try:
            tools_result = await session.list_tools()
            tools = []
            for tool in tools_result.tools:
                # MCP SDK v2: campo é input_schema (alias "inputSchema" só no wire format)
                schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
                tools.append(MCPTool(
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=schema,
                    server_name=server_name
                ))
            self.tools_cache[server_name] = tools
            logger.info(f"Cached {len(tools)} tools from {server_name}")
        except Exception as e:
            logger.error(f"Failed to cache tools from {server_name}: {e}")
            self.tools_cache[server_name] = []
    
    async def call_tool(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """Call a tool on a specific MCP server."""
        if server_name not in self.sessions:
            raise ValueError(f"MCP server {server_name} not connected")
        
        session = self.sessions[server_name]
        try:
            result = await session.call_tool(tool_name, arguments)
            return result
        except Exception as e:
            logger.error(f"Tool call failed on {server_name}.{tool_name}: {e}")
            raise
    
    async def call_tool_any(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """Try to call a tool on any server that has it."""
        for server_name, tools in self.tools_cache.items():
            for tool in tools:
                if tool.name == tool_name:
                    return await self.call_tool(server_name, tool_name, arguments)
        raise ValueError(f"Tool {tool_name} not found on any connected server")
    
    def get_all_tools(self) -> List[MCPTool]:
        """Get all available tools from all connected servers."""
        all_tools = []
        for tools in self.tools_cache.values():
            all_tools.extend(tools)
        return all_tools
    
    def get_tools_by_server(self, server_name: str) -> List[MCPTool]:
        """Get tools from a specific server."""
        return self.tools_cache.get(server_name, [])
    
    def get_tool_schema(self, server_name: str, tool_name: str) -> Optional[Dict[str, Any]]:
        """Get the input schema for a specific tool."""
        for tool in self.tools_cache.get(server_name, []):
            if tool.name == tool_name:
                return tool.input_schema
        return None
    
    async def shutdown(self) -> None:
        """Close all MCP connections."""
        logger.info("Shutting down MCP Client Manager")
        await self._exit_stack.aclose()
        self.sessions.clear()
        self.tools_cache.clear()
        self._initialized = False
    
    @property
    def is_initialized(self) -> bool:
        return self._initialized
    
    @property
    def connected_servers(self) -> List[str]:
        return list(self.sessions.keys())


# Global instance
mcp_client_manager = MCPClientManager()