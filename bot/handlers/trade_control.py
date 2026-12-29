"""Private owner commands; the trading process alone talks to the broker."""
import asyncio
import json
import logging
import os
import time
import uuid
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .. import config

router = Router()
ROOT = Path("/trio-control")
LOG = logging.getLogger(__name__)
HEALTH_TTL = 300


def owner(user, chat):
    return bool(config.ADMIN_ID > 0 and user and not user.is_bot and chat
                and chat.type == "private" and user.id == chat.id == config.ADMIN_ID)


def write(name, value):
    tmp = ROOT / (".tmp-" + uuid.uuid4().hex)
    try:
        with tmp.open("x") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(ROOT/name)
        fd = os.open(ROOT,os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        tmp.unlink(missing_ok=True)


def read(name):
    try:
        return json.loads((ROOT/name).read_text())
    except FileNotFoundError:
        return {}


def status():
    report = read("status.json")
    if not 0 <= time.time()-report.get("ts",0) < 120:
        return "Нет свежей сверки с брокером. Проверьте счёт в приложении Т-Банка.", None
    token = read("stop.json").get("id")
    if report.get("seen") != token:
        return "Запрос остановки записан. Жду подтверждения робота.", None
    if report.get("safety"):
        return "Аварийная блокировка. Новые входы запрещены. Нужна отдельная сверка счёта.", None
    if report.get("fault"):
        return "Временный сбой робота. Возобновление недоступно. Подробности: /errors.", None
    if report.get("paused"):
        text = "Торговля на паузе. "
        if report.get("parked"):
            text += "Акции закрыты. Доступные рубли размещены в TMON@ с округлением до целых паёв."
        else:
            text += (f"Позиций в акциях: {report['positions']}. Ожидаю исполнения заявок "
                     "или доступности торгов. Размещение в TMON@ ещё не подтверждено.")
    else:
        text = f"Автоторговля разрешена. Позиций в акциях: {report['positions']}."
    if report.get("paused") and report.get("parked") and token and report.get("paused")==token:
        return text,token
    return text,None


def private_message(m):
    return owner(m.from_user,m.chat) and not (m.forward_origin or m.via_bot or m.sender_chat)


def health_age(report):
    updated = report["updated"]
    now = time.time()
    if type(updated) not in (int, float) or not 0 < updated <= now:
        raise ValueError
    return now - updated


def health_report(field):
    try:
        report = read("health.json")
        age = health_age(report)
        text = report[field]
        if not isinstance(text, str) or not text.strip():
            raise ValueError
        label = "Данные устарели" if age >= HEALTH_TTL else "Обновлено"
        return f"{label}: {int(age)} сек. назад.\n{text.strip()}"
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return "Нет данных мониторинга. Запросить проверку: /diagnostics."


async def send_report(message, text):
    # Watchdog output is plain text, even when it contains HTML delimiters.
    for start in range(0, len(text), 4000):
        await message.answer(text[start:start + 4000], parse_mode=None)


@router.message(Command("health", "errors", "models"))
async def monitoring(message: Message, command):
    if not private_message(message):
        return
    field = "summary" if command.command == "health" else command.command
    await send_report(message, health_report(field))


@router.message(Command("diagnostics"))
async def diagnostics(message: Message):
    if not private_message(message):
        return
    try:
        write("diagnostics.request", int(time.time()))
    except OSError:
        await message.answer("Не удалось записать запрос диагностики.")
        return
    await message.answer("Запрос диагностики записан. Проверьте обновление: /health, /errors, /models.")


@router.message(Command("stoptrade","stop"))
@router.message(F.text.strip().lower().in_({"стоп","стоп торговля"}))
async def stop_trade(message: Message):
    if not private_message(message):
        return
    try:
        write("stop.json",{"id":uuid.uuid4().hex})
    except OSError:
        await message.answer("Не удалось записать остановку. Срочно проверьте счёт у брокера.")
        return
    await message.answer("Запрос остановки записан. Робот закроет акции и разместит доступные "
                         "рубли в TMON@ при доступности торгов. Проверка: /tradestatus. "
                         "Возобновление: /resumetrade с подтверждением.")


@router.message(Command("tradestatus","resumetrade"))
async def trade_status(message: Message, command):
    if not private_message(message):
        return
    try:
        text, token = status()
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        text, token = "Не удалось проверить статус. Проверьте счёт у брокера.", None
    if command.command == "tradestatus":
        await send_report(message, f"{text}\n\nМониторинг\n{health_report('summary')}")
        return
    if command.command != "resumetrade" or not token:
        await message.answer(text)
        return
    data = f"trio:resume:{token}:{int(time.time())}"
    button = InlineKeyboardButton(text="Разрешить торговлю",callback_data=data)
    await message.answer(text+"\nРазрешить реальные сделки T, NLMK и CHMF? Кнопка действует 2 минуты.",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))


@router.callback_query(F.data.startswith("trio:resume:"))
async def confirm_resume(query: CallbackQuery):
    if not query.message or not owner(query.from_user,query.message.chat):
        await query.answer()
        return
    try:
        _,_,token,stamp = query.data.split(":")
        if not 0 <= time.time()-int(stamp) <= 120 or status()[1] != token:
            await query.answer("Подтверждение устарело. Повторите /resumetrade.",show_alert=True)
            return
        write("resume.json",{"id":token,"ts":int(stamp)})
    except (ValueError,TypeError,OSError,KeyError):
        await query.answer("Не удалось передать разрешение.",show_alert=True)
        return
    await query.answer("Разрешение передано")
    await query.message.edit_text("Запрос возобновления передан. Сверьте результат: /tradestatus")


async def notify_watchdog(bot):
    if config.ADMIN_ID <= 0:
        return
    report = read("health.json")
    alert_id, alert = report.get("alert_id"), report.get("alert")
    if not (isinstance(alert_id, str) and alert_id.strip()
            and isinstance(alert, str) and alert.strip()):
        return
    try:
        age = health_age(report)
    except (KeyError, ValueError):
        return
    if age >= HEALTH_TTL:
        return
    delivered = read("watchdog-notified.json")
    if not isinstance(delivered, dict) or alert_id in delivered:
        return
    if len(alert) > 4000:
        alert = alert[:3950] + "…\nПодробности: /errors"
    await bot.send_message(config.ADMIN_ID, alert, parse_mode=None)
    delivered[alert_id] = int(time.time())
    write("watchdog-notified.json", delivered)


async def notify(bot):
    while True:
        try:
            report = read("status.json")
            token = report.get("paused") or report.get("resumed")
            if token and config.ADMIN_ID > 0 and report.get("seen")==read("stop.json").get("id"):
                event = ("parked" if report.get("parked") else "pending") if report.get("paused") else "resumed"
                key = {"id": token,"event":event,"safety":report.get("safety")}
                if read("notified.json") != key and 0 <= time.time()-report["ts"] < 120:
                    await bot.send_message(config.ADMIN_ID,status()[0])
                    write("notified.json",key)
        except Exception as exc:
            LOG.warning("Trade status notification: %s",type(exc).__name__)
        try:
            await notify_watchdog(bot)
        except Exception as exc:
            LOG.warning("Watchdog notification: %s", type(exc).__name__)
        await asyncio.sleep(10)
