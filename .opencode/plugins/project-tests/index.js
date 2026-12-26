export default {
  id: "project-tests",
  async setup(ctx) {
    await ctx.command.transform((editor) => {
      for (const [name, label, suite] of [
        ["bot-tests", "новостного бота", "tests/ --ignore=tests/test_bot_legacy.py"],
        ["moex-tests", "торгового бота MOEX", "trading_moex/tests/"],
      ]) {
        editor.add({
          name,
          description: `Запустить модульные тесты ${label}`,
          async execute({ sessionID, prompt, delivery }) {
            await ctx.session.prompt({
              ...prompt, sessionID, delivery,
              text: `Из корня проекта запусти .venv/bin/python -m pytest -q ${suite} --tb=short --disable-warnings.
Используй тестовые фикстуры. Не запускай test_bot_api.py, реальные рассылки, торговлю или деплой.
Не меняй файлы проекта и зависимости. Не выводи секреты и полные логи.
Сообщи число пройденных, пропущенных и упавших тестов, причины ошибок и затронутые файлы.
Дополнительный вопрос к результатам: ${prompt.text ?? ""}`,
            })
          },
        })
      }
    })
  },
}
