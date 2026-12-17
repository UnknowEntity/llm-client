# LLM Client

Run the chat with `uv run main.py`. The window opens maximized. Configure a
source and model before sending messages; prompts are sent to the selected
model provider and the conversation is kept for the current session.

Use the settings button in the header to save a source, API key, and one or
more model IDs (press Enter after each ID). Saving adds models to the selected
source and updates the shared API key for all its models. API keys are stored
in plaintext in the application's user data directory; only use keys
appropriate for local storage.

The prompt's model selector lists saved models with their sources and selects
the first by default. Provider errors are shown in the application.
Press Enter to send a prompt, or Shift+Enter to insert a line break.
While a response is pending, Enter cannot send another prompt; use Abort to
cancel the current request. The provider may still process an aborted request.

Application logic lives in `service/`; `interface/` defines the data models
and repository contracts, and `repository/` implements config-file access.
Config services accept repositories as dependencies; the LLM service makes
HTTP requests directly using supplied messages. Each chat service owns its
conversation history and adds a message pair only after a successful response.
The chat UI lives in `ui/pages/`, with shared header and model settings
components in `ui/components/`; `main.py` initializes the services and
supplies them to the page.