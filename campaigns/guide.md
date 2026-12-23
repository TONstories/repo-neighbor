# Participation · Участие · Participación

[Current selection](README.md) · [Archive](archive) · [Editor](editor.json) · [Receipts](ledger.json)

![Reserve a task, prepare the patch and submit it for review. · Забронируйте задачу, подготовьте правку и отправьте ее на ревью. · Reserva una tarea, prepara el cambio y envíalo a revisión.](../docs/images/reservation-workflow.webp)

| English | Русский | Español |
| --- | --- | --- |
| Choose a task on the current board. Click **Reserve**, adjust the session length in minutes in the issue title, and submit it here. | Выберите задачу в выпуске, нажмите **Забронировать**, укажите длительность сессии в минутах в заголовке и создайте issue здесь. | Elige una tarea, pulsa **Reservar**, ajusta los minutos en el título y abre la incidencia aquí. |
| Look up your request number in the receipt ledger. Start after confirmation. One active reservation per person. | Найдите номер своего запроса в журнале. Начните после подтверждения. У одного человека одна активная бронь. | Busca el número de tu solicitud en el registro. Empieza tras la confirmación. Una reserva activa por persona. |
| A reservation expires one hour after your time box, capped at 24 hours. Release early or record your PR before expiry. | Бронь истекает через час после сессии, максимум через 24 часа. Освободите ее раньше или привяжите свой PR до истечения. | La reserva vence una hora después de la sesión, con un máximo de 24 horas. Libérala o registra tu PR antes del vencimiento. |
| Follow the upstream project's AI and assignment rules. Check the discussion again before editing. | Соблюдайте правила проекта по ИИ и назначению исполнителей. Перед правкой проверьте обсуждение. | Respeta las reglas sobre IA y asignaciones del proyecto. Revisa la conversación antes de editar. |

Create an issue **in Repo Neighbor** with one of these exact title formats. Replace the URLs and minutes. GitHub supplies the requester identity. Only the holder can release or submit. Include the source issue URL and mandatory attribution in the PR body. Results are recorded by command issue number; the workflow closes processed requests. A failed run leaves requests available for reconciliation.

```text
rn claim https://github.com/OWNER/PROJECT/issues/123 90
rn release https://github.com/OWNER/PROJECT/issues/123
rn submit https://github.com/OWNER/PROJECT/issues/123 https://github.com/OWNER/PROJECT/pull/456
```

## How a week works

For selection and new reservations, a project needs at least 100 GitHub stars, a verified maintainer approval on an open or merged PR in the past 72 hours and public Codex or Claude Code authorship or contribution evidence. The current board drops projects that no longer qualify and fills available places from the eligible pool. Existing reservations and tracked PRs retain their original history. [Selection and roadmap](../docs/roadmap.md)

Weekly `discovery_seeds` in [the editor file](editor.json) extend the GitHub search. Seeded projects go through the same eligibility, workload and review checks as search results. Seeds carry no voting weight.

When a task lists an upstream prerequisite, confirm it with the project before starting. The board shows the prerequisite and directs contributors to the project's own coordination process. These tasks do not count towards the two reservable tasks needed for a new project. The GitHub reservation command reports the same prerequisites if a card changed after the board was published.

An `exclude` entry in the editor file removes a repository from the active board and from new selection. Use the weekly `exclude` list for a single campaign. Earlier selections and existing reservation records stay in the archive and ledger.

Each selection round records the status and coverage limits of its GitHub issue searches in `audit.json`. A partial search can still yield candidates that pass the project and review capacity checks. An unverified review queue supplies no capacity for new projects. A GitHub rate limit interrupts selection so the existing board can be retried from the next run.

If the bounded approval search cannot verify a selected project, the board hides that project's cards and keeps its allocation for the next recheck. The audit lists affected projects. A nomination or reservation encountering the same limit receives a verification message.

Monday at 09:15 Moscow time is the intended release. GitHub can delay scheduled jobs. Each new project needs at least two distinct tasks. We compare mentioned file paths and similar titles; the contributor must confirm the change is independent. A repository without sufficient review bandwidth waits. External PR decisions over the last 28 days set the weekly limit: round up decisions/4, clamp to 1–5, subtract current open external PRs and unsubmitted active reservations. Owner/member/collaborator PRs and recognized bot accounts are excluded. A bounded review sample with incomplete coverage yields zero slots. An open submitted PR counts only through the upstream queue. Results follow the original week after merge. The board is a snapshot; command processing checks live eligibility. The additional reconciliation runs every six hours.

## От отбора до решения / From selection to outcome

1. Выберите задачу на доске или через `python3 skills/repo-neighbor/scripts/quota.py find`. Проверьте актуальное одобрение сопровождающего и порог звезд. Перед началом сформируйте `brief ISSUE_URL` и проверьте исполнителя, полное обсуждение и связанные PR.
2. Проверьте CONTRIBUTING, шаблон PR, CI и обсуждение на требования об ИИ, атрибуции, назначении и CLA. Уточните доступность среды и критерий воспроизведения. В индивидуальном вкладе согласование и ревью перед отправкой нужны, только если их требует upstream. В совместном пилоте заранее запишите согласие проекта, объем и контакт ревью. CLA подписывает участник.
3. Зафиксируйте базовый SHA, воспроизведение или исходное состояние и команды проверки измененного модуля. Перед отправкой повторите `check-issue ISSUE_URL` и `check-pr PR_BODY.md`, вручную проверьте новые обсуждения и связанные PR. Отправляйте вклад в рамках разрешения участника и правил upstream.
4. В журнале храните отдельно локальный патч с проверками, отправленный PR с head SHA, наблюдение CI, решение upstream и следующий шаг с ответственным. Для открытого PR перечитывайте состояние при смене head, при изменении CI или ревью и через 30 дней после отправки. Состояние опубликованного вклада проверяйте командой отчета ниже.

## Community allocation / Распределение / Selección

[Rules, capacity, priorities and volunteer computing](../docs/allocation.md)

### Передача незавершенной работы / Handoff / Relevo

Откройте issue в Repo Neighbor с заголовком `rn handoff ISSUE_URL`. В теле укажите три строки:

1. Публичная ссылка на ветку, коммит или draft PR с вашей работой.
2. Какие проверки выполнены и с каким результатом. Если не запускали, укажите это.
3. Что именно должен сделать следующий участник.

Последний владелец брони может передать задачу и после истечения времени, пока ее не взял другой участник. Доска и квитанция следующей брони ведут на эти заметки. Пишите только публичные сведения.

**EN** — Open an issue titled `rn handoff ISSUE_URL`. Use three body lines for the public branch/commit/draft PR URL, checks and results, and the next step.
**ES** — Abre un issue con el titulo `rn handoff ISSUE_URL`. Escribe tres lineas con el enlace publico a la rama, commit o PR, las pruebas y su resultado, y el proximo paso.

### Проверки открытых PR / Open PR checks

`campaign/journey.py --live --as-of TIMESTAMP` при заполненном `--supplement` добавляет к открытым PR ожидающие проверки и проверки, требующие внимания. У снимка проверок есть свое время чтения и SHA коммита. Старые снимки могут не содержать этих данных. Для открытых PR из форков отчет также читает до 100 запусков Actions на том же head и показывает `action_required`. `match: head` означает, что GitHub связал запуск с репозиторием, веткой и коммитом форка, а номер PR в ответе отсутствовал. При недоступном API статус — `unknown`.

Для каждого workflow учитывается последний запуск и последняя попытка в пределах выборки. Запуски с явной привязкой к PR и совпадения по форку, ветке и SHA сравниваются вместе. При равных номерах запуска и попытки используется запись с явной привязкой к PR.

**EN** — A live journey report with `--as-of` shows pending checks and checks that need attention for open PRs. The report records the observation time and head commit for those checks. For open PRs from forks, the report samples up to 100 Actions runs on the same head and checks the latest run and attempt for each workflow across both match types. An explicit PR link breaks a tie. A `head` match means GitHub matched the fork, branch, and commit without returning a PR number.

**ES** — Para PR abiertos desde un fork, el informe consulta hasta 100 ejecuciones de Actions del mismo commit. Para cada workflow, evalúa la ejecución y el intento más recientes entre ambos tipos de coincidencia. Si hay empate, usa el vínculo explícito al PR.

### Отзыв после merge / Outcome feedback / Resultado

GitHub-пользователь, который влил PR, или владелец персонального репозитория может открыть issue с заголовком `rn feedback PR_URL`. Пример тела: `solved 120 20`. Первое поле — результат (solved, partial, unresolved), второе — оценка минут работы, которую заменило изменение, третье — минуты ревью. Указывайте целые числа от 0 до 99999. Повторная команда обновляет отзыв. Результат появится в отчете недели, когда задачу забронировали, рядом с заявкой и PR. Расчетная стоимость и вес голосов сохраняют прежнюю методику.

**EN** — After merge, the merger or personal repository owner can submit `rn feedback PR_URL` with `solved|partial|unresolved saved_minutes review_minutes`. A newer report replaces the previous one.
**ES** — Despues de integrar el PR, quien lo integro o el propietario del repositorio personal puede enviar `rn feedback PR_URL` con el resultado y dos cifras en minutos (trabajo ahorrado y revision).

## Coordinated pilot

Only a maintainer's explicit agreement, a bounded scope and a named reviewer qualify a partner. Add the exact public comment URL and a short verbatim acceptance quote to [pilot.json](pilot.json) after reviewing the whole discussion. Remove withdrawn consent from the active roster. The report checks the public author, role, timestamp and cited words. A vote, nomination or merged PR alone never enrolls a project.

For a joint session, add `pilot_repo` and the GitHub login in `volunteer` to the existing session record in the private supplement. Keep its unique ID, source, start and finish times, issue, outcome, reason and optional PR. Start only after both agreements. At ten sessions review capacity and outcomes before another cohort. Leave the pilot fields out of independent contributions.

```sh
python3 campaign/journey.py --live --partners campaigns/pilot.json \
  --as-of "$(date -u +%FT%TZ)" --supplement "$SUPPLEMENT" --save-snapshot "$SNAPSHOT"
```

Use `--snapshot "$SNAPSHOT"` in place of both live options to replay the same observation. Include the original timestamp. The report separates all verified submissions, the coordinated cohort and the six-month goal. Empty denominators remain unknown. If the shared desk is offline, wait for the receipt before starting. The board can refresh while claim changes remain queued.

**RU** Для совместного пилота нужны два явных согласия с объемом работы и ответственным за ревью. Первые десять сессий учитываются отдельно. При сбое общей очереди дождитесь подтверждения брони.

**ES** El piloto requiere el consentimiento de dos proyectos, un alcance y un responsable de revisión. Se registran por separado las primeras diez sesiones. Si falla la cola compartida, espera la confirmación de la reserva.
