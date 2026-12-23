# Repo Neighbor — dedica tu cuota disponible al código abierto

**[Participar desde el móvil o el ordenador](https://repo-neighbor-6b014c.appwrite.network/)**

[Cómo explorar un repositorio y comprobar un cambio](repo-field-guide.md#español)

[Consultar la cuota de Codex y activar una sesión antes del reinicio](reset-window.md)


[English](../README.md) · [Русский](ru.md) · **Español** · [Deutsch](de.md) · [Français](fr.md) · [Português](pt.md) · [简体中文](zh.md) · [日本語](ja.md) · [Українська](uk.md)

Cuando termines tus propias tareas, puedes dedicar una parte de tu cuota a una contribución revisable. Consulta el saldo en tu proveedor y fija una reserva. Por ejemplo, si faltan 35 minutos para el siguiente período de cinco horas, dedica 25 al cambio y 10 a revisarlo. Con una cuota semanal o mensual, reserva capacidad para tu trabajo futuro.

## Comunidad y presupuesto

[Cómo proponer tu propio proyecto](maintainers.md)

Propón un proyecto y vota por la próxima semana. El peso crece con las tareas aceptadas. Los informes muestran participantes, PR y valor estimado en dólares.

[Dashboard](../campaigns/reports/README.md) · [Voting](community.md) · [API donations](../sponsorship/README.md) · [Goose](../agents/goose.md) · [Mistral Vibe](../agents/vibe.md) · [Qwen Code](../agents/qwen-code.md) · [Zcode CLI](../agents/zcode.md)

## [Proyectos de la semana](../campaigns/README.md)

Reserva una tarea de la selección semanal o utiliza la búsqueda libre. Puedes indicar varios lenguajes, tiempo disponible, reserva y tipo de tarea. El comando brief genera una instrucción portátil para cualquier agente o modelo local.

[Aider](../agents/aider.md) · [Cline](../agents/cline.md) · [OpenCode](../agents/opencode.md) · [Continue](../agents/continue.md)

```sh
python3 skills/repo-neighbor/scripts/quota.py find --language Python --language TypeScript --kind tests --minutes 90 --reserve 15
python3 skills/repo-neighbor/scripts/quota.py brief https://github.com/OWNER/PROJECT/issues/123 > brief.md
```

## Primer uso

Necesitas Python 3.8+ y GitHub CLI autenticado. Ejecuta:

```sh
git clone https://github.com/TONstories/repo-neighbor.git
cd repo-neighbor
python3 skills/repo-neighbor/scripts/quota.py find --language Python --limit 3
```

Añade `--repo propietario/proyecto` para limitar la búsqueda o `--json` para obtener datos estructurados.

La selección exige 100 estrellas o más, una aprobación de un mantenedor en las últimas 72 horas y participación documentada de Codex o Claude Code. Se priorizan los cambios aceptados y se enlaza la evidencia. Una mención en el texto de una incidencia no basta.

La [ventana de reinicio](reset-window.md) comienza 12 horas antes del reinicio semanal y exige más de un 5 % disponible en cada periodo conocido. Cada voluntario decide si usa su suscripción. El [modo personal](personal-worker.md) revisa primero sus PR abiertos y usa un proveedor configurado por separado.

## Elige tu agente

En igualdad de participación verificada se da prioridad a los proyectos que figuran en [Trendshift](https://trendshift.io/). La ausencia de una ficha es neutral. Siguen vigentes los requisitos de estrellas, aprobación y participación.

La insignia de GitHub «with ChatGPT Codex Connector» también cuenta en un PR o en una incidencia o comentario de un participante del proyecto. Se [verifica la aplicación](personal-worker.md#how-a-candidate-becomes-a-pull-request) mediante los datos de GitHub. Un comentario acredita participación. Solo un PR integrado acredita un cambio aceptado.

[Codex](../agents/codex.md) · [Claude Code](../agents/claude.md) · [Gemini CLI](../agents/gemini.md) · [Cursor](../agents/cursor.md) · [GitHub Copilot](../agents/copilot.md)

> Dedica 25 minutos a una incidencia de documentación y reserva 10 para revisarla. Lee la política de contribuciones con IA y los comentarios. Comprueba que nadie esté trabajando en ella. Prepara el cambio, prueba el ejemplo y enséñame el diff y el texto del PR antes de enviarlo.

Si la búsqueda queda vacía o falta tiempo para verificar el cambio, termina la sesión. Conserva la plantilla del proyecto. **Todo PR iniciado mediante esta guía debe declarar expresamente que Repo Neighbor motivó la contribución.** Añade el párrafo exacto con su enlace que genera el primer comando y valida el archivo final con el segundo:

```sh
python3 skills/repo-neighbor/scripts/quota.py credit
python3 skills/repo-neighbor/scripts/quota.py check-pr pr-body.md
```

Si el proyecto no admite esa atribución, elige otro. La búsqueda y la validación son de solo lectura.
