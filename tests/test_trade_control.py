import time
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Message

from bot.handlers import trade_control as t


@pytest.fixture
def control(tmp_path,monkeypatch):
    monkeypatch.setattr(t,"ROOT",tmp_path)
    monkeypatch.setattr(t.config,"ADMIN_ID",42)
    return NS(chat=NS(id=42,type="private"),from_user=NS(id=42,is_bot=False),
              answer=AsyncMock(),edit_text=AsyncMock(),forward_origin=None,via_bot=None,sender_chat=None)


@pytest.mark.parametrize("text",["СТОП","Стоп торговля","  стоп  "])
async def test_stop_filter(control,text):
    msg=Message.model_validate({"message_id":1,"date":int(time.time()),"text":text,
                                "chat":{"id":42,"type":"private"},"from":{"id":42,"is_bot":False,"first_name":"Test"}})
    assert any([ (await h.check(msg))[0] for h in t.router.message.handlers if h.callback==t.stop_trade and
                 not isinstance(h.filters[0].callback,t.Command)])


@pytest.mark.parametrize("wrong",["user","chat","group","forwarded","bot"])
async def test_reject_other_senders(control,wrong):
    if wrong=="user":
        control.from_user.id=43
    if wrong=="chat":
        control.chat.id=1
    if wrong=="group":
        control.chat.type="group"
    if wrong=="forwarded":
        control.forward_origin=True
    if wrong=="bot":
        control.from_user.is_bot=True
    await t.stop_trade(control)
    for name in ("health", "errors", "models"):
        await t.monitoring(control, NS(command=name))
    await t.trade_status(control, NS(command="tradestatus"))
    await t.diagnostics(control)
    control.answer.assert_not_awaited()
    assert not (t.ROOT / "diagnostics.request").exists()
    assert not t.read("stop.json")


@pytest.mark.parametrize("name,expected", [
    ("health", "Сводка <5 & 6>"), ("errors", "Ошибок нет"), ("models", "Модели готовы"),
])
async def test_monitoring(control, name, expected):
    t.write("health.json", dict(updated=time.time(), summary="Сводка <5 & 6>",
                                errors="Ошибок нет", models="Модели готовы"))
    await t.monitoring(control, NS(command=name))
    reply = control.answer.await_args
    assert reply.args[0].splitlines() == ["Обновлено: 0 сек. назад.", expected]
    assert reply.kwargs["parse_mode"] is None


@pytest.mark.parametrize("raw", [None, "{", "[]", '{"updated": "bad", "summary": "OK"}'])
async def test_monitoring_unavailable(control, raw):
    if raw is not None:
        (t.ROOT / "health.json").write_text(raw)
    await t.monitoring(control, NS(command="health"))
    assert "Нет данных мониторинга" in control.answer.await_args.args[0]


async def test_status_with_stale_health(control):
    t.write("health.json", dict(updated=time.time() - 600, summary="Старая сводка"))
    t.write("status.json", dict(ts=time.time(), positions=2))
    await t.trade_status(control, NS(command="tradestatus"))
    text = control.answer.await_args.args[0]
    assert "Позиций в акциях: 2" in text
    assert "Данные устарели" in text and "Старая сводка" in text
    assert "reply_markup" not in control.answer.await_args.kwargs


async def test_diagnostics_request(control):
    request = t.ROOT / "diagnostics.request"
    request.write_text("1")
    before = int(time.time())
    with request.open() as old:
        await t.diagnostics(control)
        assert old.read() == "1"
    assert before <= int(request.read_text()) <= int(time.time())
    assert list(t.ROOT.iterdir()) == [request]
    assert "/health" in control.answer.await_args.args[0]


async def test_diagnostics_unavailable(control, monkeypatch):
    monkeypatch.setattr(t, "ROOT", t.ROOT / "missing")
    await t.diagnostics(control)
    assert "Не удалось" in control.answer.await_args.args[0]


async def test_watchdog_delivery(control):
    bot = NS(send_message=AsyncMock())
    report = dict(updated=time.time(), alert_id="one", alert="Сбой <API>")
    for key in ("one", "one", "two", "one"):
        t.write("health.json", dict(report, alert_id=key))
        await t.notify_watchdog(bot)
    assert bot.send_message.await_count == 2
    bot.send_message.assert_awaited_with(42, report["alert"], parse_mode=None)
    assert set(t.read("watchdog-notified.json")) == {"one", "two"}


async def test_watchdog_retry_after_failure(control):
    bot = NS(send_message=AsyncMock(side_effect=OSError))
    t.write("health.json", dict(updated=time.time(), alert_id="one", alert="Сбой"))
    with pytest.raises(OSError):
        await t.notify_watchdog(bot)
    assert not t.read("watchdog-notified.json")
    bot.send_message.side_effect = None
    await t.notify_watchdog(bot)
    assert "one" in t.read("watchdog-notified.json")


@pytest.mark.parametrize("changes", [
    {"updated": time.time() - 600}, {"updated": time.time() + 600},
    {"updated": None}, {"alert_id": ""}, {"alert": " "}, {"alert": 1},
])
async def test_watchdog_skips_invalid_or_stale(control, changes):
    bot = NS(send_message=AsyncMock())
    report = dict(updated=time.time(), alert_id="one", alert="Сбой")
    t.write("health.json", dict(report, **changes))
    await t.notify_watchdog(bot)
    bot.send_message.assert_not_awaited()
    assert not t.read("watchdog-notified.json")


async def test_temporary_fault_blocks_resume(control):
    t.write("stop.json", {"id": "one"})
    report = dict(ts=time.time(), seen="one", paused="one", parked=True, fault=True)
    t.write("status.json", report)
    await t.trade_status(control, NS(command="resumetrade"))
    assert "Временный сбой" in control.answer.await_args.args[0]
    assert "reply_markup" not in control.answer.await_args.kwargs
    t.write("status.json", dict(report, safety=True))
    assert "Аварийная блокировка" in t.status()[0]


async def test_owner_confirmation_and_new_stop(control):
    await t.stop_trade(control)
    token=t.read("stop.json")["id"]
    assert not t.status()[1]
    report=dict(ts=time.time(),seen=token,paused=token,parked=True,safety=False)
    t.write("status.json",report)
    await t.trade_status(control,NS(command="resumetrade"))
    button=control.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    q=NS(message=control,from_user=control.from_user,data=button.callback_data,answer=AsyncMock())
    assert len(q.data.encode())<=64 and not t.read("resume.json")
    for change in ({"safety":True},{"fault":True},{"parked":False,"positions":1},{"ts":0}):
        t.write("status.json",dict(report,**change))
        await t.confirm_resume(q)
        assert not t.read("resume.json")
    t.write("status.json",report)
    await t.confirm_resume(q)
    assert t.read("resume.json")["id"]==token
    (t.ROOT/"resume.json").unlink()
    await t.stop_trade(control)
    assert t.read("stop.json")["id"]!=token
    await t.confirm_resume(q)
    assert not t.read("resume.json")
