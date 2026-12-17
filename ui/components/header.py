from collections.abc import Callable


def render_header(ui, label: str, on_settings_click: Callable[[], None]) -> None:
    ui.add_css("""
        .app-header {
            flex: none; width: 100%; padding: 18px 32px;
            background: white; border-bottom: 1px solid #e8eaf2;
        }
        .brand-icon {
            display: flex; align-items: center; justify-content: center;
            width: 42px; height: 42px; border-radius: 13px;
            background: #5854d6; color: white;
        }
        .brand-title { font-size: 16px; font-weight: 700; line-height: 1.3; }
        .header-muted { color: #858b9f; font-size: 12px; }
        .demo-badge {
            color: #6b679f; background: #f1f0fc; border-radius: 99px;
            font-size: 12px; font-weight: 600; padding: 6px 12px;
        }
        @media (max-width: 600px) {
            .app-header { padding: 14px 18px; }
        }
    """)
    with ui.row().classes("app-header items-center justify-between no-wrap"):
        with ui.row().classes("items-center no-wrap gap-3"):
            with ui.element("div").classes("brand-icon"):
                ui.icon("forum", size="22px")
            with ui.column().classes("gap-0"):
                ui.label("LLM Client").classes("brand-title")
                ui.label("Your conversation space").classes("header-muted")
        with ui.row().classes("items-center no-wrap"):
            ui.label(label).classes("demo-badge")
            ui.button(icon="settings", on_click=on_settings_click).props(
                "flat round"
            ).tooltip("Model settings")
