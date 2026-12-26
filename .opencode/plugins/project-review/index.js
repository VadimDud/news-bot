export default {
  id: "project-review",
  async setup(ctx) {
    await ctx.command.transform((editor) => {
      editor.add({
        name: "project-check",
        description: "Проверить изменения, риски и покрытие тестами перед коммитом",
        async execute({ sessionID, prompt, delivery }) {
          await ctx.session.prompt({
            ...prompt, sessionID, delivery,
            text: `Проведи ревью без изменения файлов, коммитов и деплоя. Начни с git status --short,
git diff --stat и git diff --cached --stat. Проверяй только относящиеся к задаче изменения.
Не открывай .env, ключи, базы, логи и бинарные файлы. Не показывай значения секретов.
Для bot/ проверь миграцию существующей SQLite, дедупликацию рассылок и локализацию.
Для trading_moex/ учитывай его AGENTS.md, UTC/МСК, отсутствие данных из будущего
и случайного включения экспериментальных стратегий в реальные сигналы.
Сопоставь изменённые модули с конкретными тестами в tests/ и trading_moex/tests/.
Укажи проблемы по важности с файлом и строкой, пробелы покрытия и команды проверки.
Фокус ревью: ${prompt.text ?? ""}`,
          })
        },
      })
    })
  },
}
