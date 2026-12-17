from collections.abc import Callable

from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

from interface.mcp_server import McpServer
from interface.user_config import AvailableSource
from service.mcp_servce_service import McpServiceService
from service.user_config_service import UserConfigService
from utils.logger import logger


class ModelSettings:
    def __init__(
        self,
        ui,
        user_config: UserConfigService,
        on_save: Callable[[], None] | None = None,
        mcp_service: McpServiceService | None = None,
    ):
        self.ui = ui
        self.user_config = user_config
        self.on_save = on_save
        self.mcp_service = (
            mcp_service if mcp_service is not None
            else McpServiceService(user_config.config.mcp_servers)
        )

    def render(self):
        with self.ui.dialog() as dialog, self.ui.card().classes("w-full max-w-lg"):
            self.ui.label("Settings").classes("text-h6")
            with self.ui.tabs().classes("w-full") as tabs:
                models_tab = self.ui.tab("Model")
                servers_tab = self.ui.tab("MCP servers")
                tools_tab = self.ui.tab("Tools")
            with self.ui.tab_panels(tabs, value=models_tab).classes("w-full"):
                with self.ui.tab_panel(models_tab):
                    self._render_models(dialog)
                with self.ui.tab_panel(servers_tab):
                    self._render_mcp_servers()
                with self.ui.tab_panel(tools_tab):
                    self._render_mcp_tools()
            with self.ui.row().classes("w-full justify-end"):
                self.ui.button("Close", on_click=dialog.close).props("flat no-caps")
        return dialog

    def _render_models(self, dialog):
        with self.ui.column().classes("w-full"):
            source = self.ui.select(
                {
                    item.value: item.name.replace("_", " ").title()
                    for item in AvailableSource
                },
                label="Source",
                value=next(iter(AvailableSource)).value,
            ).classes("w-full")
            overwrite = self.ui.checkbox("Overwrite existing API key")
            warning = self.ui.label(
                "Warning: overwriting the API key will permanently replace the old key. "
                "The old key will be lost forever."
            ).style("color: #c62828; font-size: 12px")
            api_key = self.ui.input(
                "API key", password=True, password_toggle_button=True
            ).classes("w-full")
            models = (
                self.ui.select([], label="Models", multiple=True, new_value_mode="add-unique")
                .props("use-chips")
                .classes("w-full")
            )
            self.ui.label("Type a model ID and press Enter to add it.").style(
                "color: #858b9f; font-size: 12px"
            )
            self.ui.label(
                "Saving adds models; existing models cannot be removed here. "
                "The API key is shared by all models from this source."
            ).style("color: #858b9f; font-size: 12px")

            def update_key_fields():
                source_config = self.user_config.config.model.get(
                    AvailableSource(source.value)
                )
                has_key = bool(source_config and source_config.api_key)
                overwrite.visible = has_key
                warning.visible = has_key
                api_key.visible = not has_key or bool(overwrite.value)
                if not api_key.visible:
                    api_key.value = ""

            def load_source():
                source_config = self.user_config.config.model.get(
                    AvailableSource(source.value)
                )
                names = (
                    [model.model_name for model in source_config.models]
                    if source_config
                    else []
                )
                models.set_options(names, value=names)
                api_key.value = ""
                overwrite.value = False
                update_key_fields()

            source.on_value_change(load_source)
            overwrite.on_value_change(update_key_fields)
            dialog.on_value_change(lambda event: load_source() if event.value else None)
            load_source()

            def save():
                if self.save(
                    source.value, api_key.value, models.value, bool(overwrite.value)
                ):
                    api_key.value = ""
                    dialog.close()

            with self.ui.row().classes("w-full justify-end"):
                self.ui.button("Cancel", on_click=dialog.close).props("flat no-caps")
                self.ui.button("Save", on_click=save).props("unelevated no-caps")

    def _render_mcp_servers(self):
        self.ui.label("Connect to an already running MCP server by URL.")
        name = self.ui.input("Server name").classes("w-full")
        url = self.ui.input("Server URL", placeholder="http://localhost:8000/mcp").classes("w-full")
        server_list = self.ui.column().classes("w-full")

        def update_servers():
            server_list.clear()
            with server_list:
                if not self.mcp_service.mcp_servers:
                    self.ui.label("No MCP servers configured.")
                for server in self.mcp_service.mcp_servers:
                    status = (
                        "Tools loaded" if server.name in self.mcp_service.tools
                        else "Not checked"
                    )
                    self.ui.label(f"{server.name} — {status}")

        async def connect():
            connect_button.disable()
            try:
                if await self.connect_mcp_server(name.value or "", url.value or ""):
                    name.value = ""
                    url.value = ""
                update_servers()
                self._update_tool_list()
            finally:
                connect_button.enable()

        connect_button = self.ui.button("Connect and save", on_click=connect)
        update_servers()
        self._update_server_list = update_servers

    def _render_mcp_tools(self):
        self.ui.label("Tools are loaded when a server is connected or refreshed.")
        tool_list = self.ui.column().classes("w-full")

        def update_tools():
            tool_list.clear()
            with tool_list:
                if not self.mcp_service.mcp_servers:
                    self.ui.label("No MCP servers configured.")
                for server in self.mcp_service.mcp_servers:
                    self.ui.label(server.name).classes("text-subtitle1")
                    tools = self.mcp_service.tools.get(server.name)
                    if tools is None:
                        self.ui.label("Not checked or connection failed.")
                    elif not tools:
                        self.ui.label("No tools available.")
                    else:
                        for tool in tools:
                            self.ui.label(tool.function.name)
                            if tool.function.description:
                                self.ui.label(tool.function.description).classes("text-caption")

        async def refresh():
            refresh_button.disable()
            try:
                for server in self.mcp_service.mcp_servers:
                    try:
                        await self.mcp_service.get_server_tools(server.name)
                    except Exception as error:
                        logger.error("MCP connection failed (%s)", type(error).__name__)
                        self.ui.notify(
                            f"Could not load tools from {server.name}.",
                            type="negative",
                        )
                self._update_server_list()
                update_tools()
            finally:
                refresh_button.enable()

        refresh_button = self.ui.button("Refresh tools", on_click=refresh)
        self._update_tool_list = update_tools
        update_tools()

    async def connect_mcp_server(self, name: str, url: str) -> bool:
        name, url = name.strip(), url.strip()
        if not name or not url:
            self.ui.notify("Enter a server name and URL.", type="negative")
            return False
        try:
            TypeAdapter(AnyHttpUrl).validate_python(url)
        except ValidationError:
            self.ui.notify("Enter a valid HTTP or HTTPS server URL.", type="negative")
            return False
        if self.mcp_service.get_mcp_server(name) is not None:
            self.ui.notify("An MCP server with this name already exists.", type="negative")
            return False
        server = McpServer(name=name, url=url)
        try:
            tools = await self.mcp_service.discover_tools(server)
        except Exception as error:
            logger.error("MCP connection failed (%s)", type(error).__name__)
            self.ui.notify("Could not connect to the MCP server.", type="negative")
            return False
        try:
            self.user_config.save_mcp_server(server)
        except (OSError, ValidationError, ValueError) as error:
            logger.error("Could not save MCP server (%s)", type(error).__name__)
            self.ui.notify("Could not save the MCP server.", type="negative")
            return False
        self.mcp_service.add_mcp_server(server)
        self.mcp_service.tools[name] = tools
        self.ui.notify("MCP server connected and saved.", type="positive")
        return True

    def save(self, source_value, api_key, model_names, overwrite=False):
        try:
            source = AvailableSource(source_value)
        except ValueError:
            self.ui.notify("Select a valid source.", type="negative")
            return False

        api_key = api_key.strip()
        source_config = self.user_config.config.model.get(source)
        if source_config and source_config.api_key and not overwrite:
            api_key = source_config.api_key
        names = list(dict.fromkeys(name.strip() for name in model_names if name.strip()))
        if not api_key or not names:
            self.ui.notify(
                "Enter an API key and at least one model ID.", type="negative"
            )
            return False

        try:
            self.user_config.save_models(source, api_key, names)
        except (OSError, ValidationError) as error:
            logger.error("Could not save model settings (%s)", type(error).__name__)
            self.ui.notify(
                "Could not save model settings. Check the application logs.",
                type="negative",
            )
            return False

        if self.on_save is not None:
            self.on_save()
        self.ui.notify("Model settings saved.", type="positive")
        return True
