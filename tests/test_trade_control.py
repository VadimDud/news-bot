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
    assert not t.read("stop.json")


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
    for change in ({"safety":True},{"parked":False,"positions":1},{"ts":0}):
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
