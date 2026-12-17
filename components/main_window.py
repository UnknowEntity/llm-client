from components.base import Base


class MainWindow(Base):
    def __init__(self, ui):
        super().__init__()
        self.ui = ui

    def render(self):
        self.ui.colors(primary="#5854d6")
        self.ui.add_css("""
            body { margin: 0; background: #f7f8fc; color: #24283b; }
            .nicegui-content { padding: 0; gap: 0; width: 100%; }
            .app-shell { height: 100vh; height: 100dvh; width: 100%; gap: 0; }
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
            .muted { color: #858b9f; font-size: 12px; }
            .demo-badge {
                color: #6b679f; background: #f1f0fc; border-radius: 99px;
                font-size: 12px; font-weight: 600; padding: 6px 12px;
            }
            .chat-scroll { flex: 1 1 0; min-height: 0; width: 100%; }
            .chat-content { width: min(100%, 800px); margin: 0 auto; padding: 32px 24px; gap: 0; }
            .conversation-title { font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }
            .conversation-subtitle { color: #858b9f; font-size: 13px; margin: 4px 0 28px; }
            .messages { width: 100%; gap: 4px; }
            .messages .q-message { width: 100%; margin-bottom: 18px; }
            .messages .q-message-name { color: #787f94; font-size: 12px; font-weight: 600; margin-bottom: 6px; }
            .messages .q-message-text {
                max-width: min(100%, 580px); padding: 12px 16px;
                border-radius: 16px; box-shadow: none; line-height: 1.55;
                overflow-wrap: anywhere;
            }
            .messages .q-message-text--received { background: white !important; color: #34394b !important; border: 1px solid #e9ebf3; }
            .messages .q-message-text--sent { margin-left: auto; background: #eae9ff !important; color: #343064 !important; }
            .messages .q-message-text:before { display: none; }
            .composer-area { flex: none; width: 100%; padding: 12px 24px 20px; background: #f7f8fc; }
            .composer-inner { width: min(100%, 752px); margin: 0 auto; gap: 8px; }
            .composer {
                width: 100%; background: white; border: 1px solid #e2e5ef;
                border-radius: 16px; padding: 10px 12px 10px 16px;
                box-shadow: 0 8px 24px rgba(37, 43, 76, 0.06);
            }
            .composer:focus-within { border-color: #9c99ed; }
            .prompt-input { flex: 1; min-width: 0; }
            .prompt-input .q-field__control { min-height: 60px; }
            .prompt-input textarea { line-height: 1.5; }
            .send-button { border-radius: 11px; }
            .composer-note { text-align: center; width: 100%; font-size: 11px; color: #969caf; }
            @media (max-width: 600px) {
                .app-header { padding: 14px 18px; }
                .chat-content { padding: 24px 16px; }
                .composer-area { padding: 8px 16px 16px; }
            }
        """)
