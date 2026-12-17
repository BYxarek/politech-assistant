import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import main as bot


class BotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        area = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(area)
        values = {
            "DATA_DIR": root, "PDF_PATH": root / "substitutions.pdf", "DB_FILE": root / "bot.db",
            "_db": None, "_admin_state": {}, "_password_prompts": {}, "_rate": {}, "_muted_until": {},
            "_broadcast_lock": None, "_broadcast_in_progress": False, "BOOTSTRAP_IDS": {900},
            "SUPER_IDS": {900}, "ADMIN_PASSWORD": "fake-admin", "SUPER_ADMIN_PASSWORD": "fake-super",
        }
        self.enterContext(patch.multiple(bot, **values))
        self.messages = self.enterContext(patch.object(bot, "send_message", AsyncMock(return_value={"ok": True})))
        self.edits = self.enterContext(patch.object(bot, "edit_message", AsyncMock(return_value={"ok": True})))
        self.documents = self.enterContext(patch.object(bot, "send_document", AsyncMock(return_value={"ok": True})))
        self.photos = self.enterContext(patch.object(bot, "send_photo", AsyncMock(return_value={"ok": True})))
        self.api = self.enterContext(patch.object(bot, "api", AsyncMock(return_value={"ok": True})))
        self.enterContext(patch.object(bot, "_fetch_pdf_from_site", return_value=b"%PDF-test"))
        self.addCleanup(bot.db().close)

    @staticmethod
    async def message(text, user=100):
        await bot.dispatch({"message": {
            "chat": {"id": user, "type": "private"},
            "from": {"id": user, "username": f"test{user}", "first_name": "<Тест>"},
            "message_id": 42,
            "text": text,
        }})

    @staticmethod
    async def button(data, user=100):
        await bot.dispatch({"callback_query": {
            "id": "test", "data": data, "from": {"id": user, "username": f"test{user}"},
            "message": {"chat": {"id": user, "type": "private"}, "message_id": 25},
        }})

    async def test_registered_commands_respond(self):
        await bot.setup_commands()
        commands = self.api.await_args_list[0].args[1]["commands"]
        self.assertEqual(len(commands), 17)
        for item in commands:
            with self.subTest(command=item["command"]):
                counts = sum(mock.await_count for mock in (self.messages, self.documents, self.photos))
                await self.message("/" + item["command"])
                self.assertGreater(sum(mock.await_count for mock in (self.messages, self.documents, self.photos)), counts)

    async def test_grouped_menus_and_pdf(self):
        await self.message("/start")
        _, welcome, markup = self.messages.await_args.args
        self.assertIn("&lt;Тест&gt;", welcome)
        self.assertEqual([len(row) for row in markup["inline_keyboard"]], [1, 2, 2, 2])
        for route in bot.SECTIONS:
            await self.button(route)
            self.assertEqual(self.edits.await_args.args[2:], bot.section_screen(route))
        await self.button("sched:0")
        self.assertEqual(self.documents.await_args.args[2], "1 курс.pdf")
        await self.button("k1:floor:0")
        self.assertEqual(self.photos.await_args.args[1], bot.KORPUS1_IMAGES[0][1])
        await self.button("rules:2")
        self.assertIn("образовательного процесса", self.edits.await_args.args[2].lower())

    async def test_admin_and_support_reply(self):
        await self.message("/admin")
        self.assertNotIn(100, bot._password_prompts)
        await self.message("/admin", 900)
        await self.message("fake-super", 900)
        self.assertTrue(bot.is_super(900))
        self.assertNotIn("fake-super", str(bot.db().execute("SELECT action FROM activity").fetchall()))
        await self.button("support:write")
        await self.message("Синтетическое обращение")
        self.assertEqual(bot.count_open_tickets(), 1)
        await self.button("sup:reply:1", 900)
        await self.message("Проверено", 900)
        self.assertTrue(any(
            call.args[0] == 100 and "Проверено" in call.args[1]
            for call in self.messages.await_args_list
        ))
        self.assertEqual(bot.count_open_tickets(), 0)
        await self.message("/logout", 900)
        self.assertFalse(bot.is_admin(900))

    async def test_password_prompt_expiry_and_message_cleanup(self):
        await self.message("/admin", 900)
        self.assertIn(900, bot._password_prompts)
        bot._password_prompts[900] = (0, False)
        await self.message("fake-super", 900)
        self.assertFalse(bot.is_admin(900))
        self.api.assert_any_await("deleteMessage", {"chat_id": 900, "message_id": 42})
        await self.message("synthetic-secret-outside-form", 900)
        history = str(bot.db().execute("SELECT action FROM activity").fetchall())
        self.assertNotIn("fake-super", history)
        self.assertNotIn("synthetic-secret-outside-form", history)

    async def test_login_limit_survives_reopen_and_blocks_correct_password(self):
        for _ in range(bot.LOGIN_ATTEMPTS):
            await self.message("/admin", 900)
            await self.message("fake-invalid", 900)
        connection = bot._db
        bot._db = None
        self.addCleanup(lambda: bot._db.close())
        await self.message("/admin", 900)
        self.assertIn("Слишком много попыток", self.messages.await_args.args[1])
        self.assertNotIn(900, bot._password_prompts)
        await self.message("fake-super", 900)
        self.assertFalse(bot.is_admin(900))
        bot.db().execute("UPDATE login_attempts SET expires_at=0 WHERE chat_id=900")
        await self.message("/admin", 900)
        await self.message("fake-super", 900)
        self.assertTrue(bot.is_super(900))
        self.assertIsNot(bot._db, connection)

    async def test_admin_password_does_not_elevate_and_group_input_is_ignored(self):
        await self.message("/admin", 900)
        await self.message("fake-admin", 900)
        self.assertTrue(bot.is_admin(900))
        self.assertFalse(bot.is_super(900))
        await self.button("adm:superlogin", 900)
        await bot.dispatch({"message": {
            "chat": {"id": -900, "type": "group"}, "from": {"id": 900},
            "text": "fake-super", "message_id": 43,
        }})
        self.assertFalse(bot.is_super(900))
        await self.message("fake-admin", 900)
        self.assertFalse(bot.is_super(900))
        await self.button("adm:superlogin", 900)
        await self.message("fake-super", 900)
        self.assertTrue(bot.is_super(900))

    async def test_background_refresh_broadcasts_changed_pdf_once(self):
        await self.message("/start")
        await self.message("/start", 200)
        await self.button("settings:toggle", 200)
        bot.save_pdf(b"%PDF-old", bot.PDF_PATH)
        with patch.object(bot, "send_document_bcast", AsyncMock(return_value={"ok": True})) as send:
            await bot._refresh_bg()
            await bot._refresh_bg()
            self.assertEqual(send.await_count, 1)
            self.assertEqual(send.await_args.args[0], 100)
            self.assertEqual(bot.PDF_PATH.read_bytes(), b"%PDF-test")

    def test_assets_exist(self):
        files = [path for _, path, _ in bot.SCHEDULES]
        files += [bot.GUIDE_PDF, bot.GRAPH_PDF, bot.RULES_PDF, bot.DORM_RULES_PDF, bot.ZAYAV_PDF]
        for path in files:
            self.assertTrue(path.read_bytes().startswith(b"%PDF-"), path.name)
        photos = [path for _, path in bot.KORPUS1_IMAGES + bot.FLOOR_IMAGES] + [bot.ZVONKI_IMAGE]
        for path in photos:
            self.assertTrue(path.read_bytes().startswith(b"\xff\xd8"), path.name)


if __name__ == "__main__":
    unittest.main()
