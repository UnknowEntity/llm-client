import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, call, patch

from interface.llm_api import CompletionError
from interface.user_config import UserConfig
from service.user_config_service import UserConfigService
from ui.pages.chat import ChatPage


def make_page(ui, on_send):
    page = ChatPage(ui, UserConfigService(UserConfig(model={})), Mock(messages=[]))
    page.on_send = on_send
    return page


class PromptSendTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_displays_details_and_requires_approval(self):
        class Dialog:
            is_deleted = False

            def __init__(self):
                self.result = asyncio.get_running_loop().create_future()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def __await__(self):
                return self.result.__await__()

            def submit(self, result):
                self.result.set_result(result)

            def delete(self):
                self.is_deleted = True

        for action, expected in (("Approve", True), ("Deny", False), ("close", False)):
            with self.subTest(action=action):
                dialog = Dialog()
                ui = MagicMock()
                ui.dialog.return_value = dialog
                page = ChatPage(ui, UserConfigService(UserConfig(model={})), Mock(messages=[]))
                task = asyncio.create_task(page._confirm_tool("server", "search", {"query": "hello"}))
                await asyncio.sleep(0)
                self.assertFalse(task.done())
                ui.label.assert_any_call("Server: server")
                ui.label.assert_any_call("Tool: search")
                ui.label.assert_any_call('{\n  "query": "hello"\n}')
                if action == "close":
                    dialog.submit(None)
                else:
                    button_call = next(
                        call for call in ui.button.call_args_list if call.args[0] == action
                    )
                    button_call.kwargs["on_click"]()
                self.assertIs(await task, expected)
                self.assertTrue(dialog.is_deleted)

    async def test_page_sends_and_displays_response(self):
        chat = Mock(messages=[], completion=AsyncMock(return_value="answer"))
        page = ChatPage(Mock(), UserConfigService(UserConfig(model={})), chat)
        with patch.object(page, "_add_message") as add_message:
            await page.on_send("open_router", "model", "question")
        chat.completion.assert_awaited_once_with(
            "open_router", "model", "question", confirm_tool=page._confirm_tool
        )
        self.assertEqual(
            add_message.call_args_list,
            [call("question", sent=True), call("answer", sent=False)],
        )

    async def test_page_reports_completion_error(self):
        chat = Mock(
            messages=[], completion=AsyncMock(side_effect=CompletionError("failed"))
        )
        ui = Mock()
        page = ChatPage(ui, UserConfigService(UserConfig(model={})), chat)
        with patch.object(page, "_add_message") as add_message:
            await page.on_send("open_router", "model", "question")
        add_message.assert_called_once_with("question", sent=True)
        ui.notify.assert_called_once_with("failed", type="negative")

    async def test_missing_model_notifies_without_sending(self):
        on_send = AsyncMock()
        ui = Mock()
        prompt = make_page(ui, on_send)
        await prompt._send()
        ui.notify.assert_called_once_with(
            "Select a model before sending.", type="negative"
        )
        on_send.assert_not_awaited()

    async def test_send_lock_is_released_if_callback_fails(self):
        prompt = make_page(Mock(), AsyncMock(side_effect=RuntimeError("failed")))
        prompt.model_select = Mock(value=("open_router", "model"))
        prompt.prompt = Mock(value="question")
        with self.assertRaises(RuntimeError):
            await prompt._send()
        self.assertFalse(prompt.is_sending)

    async def test_keyboard_send_uses_value_from_key_event(self):
        on_send = AsyncMock()
        prompt = make_page(Mock(), on_send)
        prompt.model_select = Mock(value=("open_router", "model"))
        prompt.prompt = Mock(value="stale value")

        await prompt._on_prompt_keydown(Mock(args="first line\nsecond line"))

        on_send.assert_awaited_once_with(
            "open_router", "model", "first line\nsecond line"
        )
        self.assertEqual(prompt.prompt.value, "")

    async def test_abort_cancels_send_and_enter_does_not_send_while_waiting(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def send(source, model, text):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        on_send = AsyncMock(side_effect=send)
        ui = Mock()
        prompt = make_page(ui, on_send)
        prompt.model_select = Mock(value=("open_router", "model"))
        prompt.prompt = Mock(value="first")
        prompt.send_button = Mock()

        sending = asyncio.create_task(prompt._send())
        await asyncio.wait_for(started.wait(), timeout=1)
        prompt.send_button.set_text.assert_called_with("Abort")
        prompt.prompt.value = "draft"
        await prompt._on_prompt_keydown(Mock(args="draft"))
        self.assertEqual(on_send.await_count, 1)
        self.assertEqual(prompt.prompt.value, "draft")

        await prompt._on_button_click()
        await asyncio.wait_for(sending, timeout=1)
        self.assertTrue(cancelled.is_set())
        self.assertFalse(prompt.is_sending)
        prompt.send_button.set_text.assert_called_with("Send")
        prompt.send_button.enable.assert_called_once()
        ui.notify.assert_called_once_with(
            "Response aborted. A tool already started may still run.", type="info"
        )

        on_send.side_effect = None
        await prompt._on_button_click()
        on_send.assert_awaited_with("open_router", "model", "draft")

    async def test_external_cancellation_is_propagated(self):
        started = asyncio.Event()

        async def send(source, model, text):
            started.set()
            await asyncio.Event().wait()

        prompt = make_page(Mock(), send)
        prompt.model_select = Mock(value=("open_router", "model"))
        prompt.prompt = Mock(value="question")
        sending = asyncio.create_task(prompt._send())
        await asyncio.wait_for(started.wait(), timeout=1)
        sending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await sending
        self.assertFalse(prompt.is_sending)


if __name__ == "__main__":
    unittest.main()
