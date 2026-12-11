# kirmen-studio-mcp

An [MCP](https://modelcontextprotocol.io) server that lets AI assistants
such as Claude Code and Antigravity work with
[Kirmen Studio](https://kirmen.medinstech.com), the filament winding
application, running on the same computer.

The assistant can open a project, generate the winding program (G-code),
follow the generation, read the analysis verdicts (winding angle, coverage,
wall thickness, slip, head reach, motion), read the laminate report, look
at the 3-D view and export the program or the production report. Every
answer is what Kirmen Studio itself computed, the same numbers its windows
show.

## How it works

```
AI assistant (Claude Code, Antigravity, ...)
   | MCP over stdio
   v
kirmen-studio-mcp          this package
   | local connection, 127.0.0.1 only, with a key
   v
Kirmen Studio              the application on this computer
```

- Kirmen Studio opens its connection only when you allow it in its
  settings. It listens on this computer only (127.0.0.1) and writes a
  fresh key to a file in your user profile at each start.
- This server reads that key from the file. Your assistant's
  configuration holds no key and can be shared.
- The application decides what a tool may do. The server forwards calls
  and answers and makes no other connection.
- The tools come from the running application, so a newer Kirmen Studio
  brings its new tools without a new version of this package. While the
  application is closed, the assistant still sees the tool list and every
  call answers with what to do.

## Requirements

- Windows, Kirmen Studio with the MCP connection setting.
- Python 3.10 or newer, or [uv](https://docs.astral.sh/uv/).

The MCP connection is part of the base product.

## Set up

1. In Kirmen Studio, open **Settings > Artificial intelligence tools** and
   turn on **Allow MCP connections**. A plug icon in the title bar shows
   when an assistant is connected, and disconnects it with one click.
2. Add the server to your assistant.

### Claude Code

```
claude mcp add kirmen-studio -- uvx kirmen-studio-mcp
```

### Antigravity

Add the server to Antigravity's MCP configuration,
`%USERPROFILE%\.gemini\config\mcp_config.json` (the file Antigravity 1.5
reads; older releases kept a copy under `.gemini\antigravity*`, which is no
longer read). Keep the other entries and add:

```json
{
  "mcpServers": {
    "kirmen-studio": {
      "command": "uvx",
      "args": ["kirmen-studio-mcp"]
    }
  }
}
```

### Other MCP clients

Any client that starts a stdio server works the same way: the command is
`uvx kirmen-studio-mcp`, or `kirmen-studio-mcp` after
`pip install kirmen-studio-mcp`.

## Tools

| Tool | What it does |
|---|---|
| `status` | The application's state: version, open project, unsaved changes, generation, simulation. |
| `get_project` | The open project as it would be saved: mandrel, process values, part targets, winding plan. |
| `get_machine` | A summary of the active machine profile. |
| `get_generation` | A summary of the last generated program: winding time, fibre length (in all, per winding and for the transitions between windings), warnings, the capabilities it needs, whether it is stale. Never the program text. |
| `get_analysis` | One analysis of the simulation (`angle`, `coverage`, `thickness`, `slip`, `defects`, `reach`, `motion`): verdict, reason, key numbers, a table. |
| `get_laminate_report` | The laminate report's verdict for the open project. |
| `get_gcode` | A page of the generated program. |
| `get_view_image` | The 3-D view as you see it now, as a PNG. |
| `open_project` | Open a project file or a shipped example. |
| `generate` | Generate the program, as the Generate button does. Returns a job. |
| `get_job` | A job's state and progress. Waits for it to end, up to a limit. |
| `cancel_job` | Stop a running job. |
| `export_gcode` | Write the program to a file in the MCP output folder. Never overwrites. |
| `export_report_pdf` | Write the production report (PDF) to the MCP output folder. Never overwrites. |

The running application's list is the authority: the assistant sees its
descriptions and input schemas.

Verdicts are `pass`, `fail`, `not_judged` (deliberately not judged) and
`not_evaluated` (an input is missing, for example the working pressure).
A result also carries `revision`: pass it back as `if_revision` to a
writing tool, which then refuses if the project changed in between.

## Errors

A failed call answers with an error object: `code`, `message_en`,
`message_tr` (Turkish), sometimes more fields.

| Code | Meaning |
|---|---|
| `app_unavailable` | Kirmen Studio is not running, or its MCP connection is off. |
| `connection_failed` | The application did not accept the connection or the connection broke. |
| `protocol_unsupported` | The application and this server speak different protocol versions: update one of them. |
| `timeout` | The application did not answer in time. |
| `busy` | A dialog is open or a generation is running in the application. |
| `unsaved_changes` | The open project has unsaved changes. Save it in the application first. |
| `revision_mismatch` | The project changed after the result you passed as `if_revision`. |
| `no_project`, `not_generated`, `simulation_not_ready` | Something the tool reads is not there yet. |
| `refused` | The application refused, with its own reason (for example a winding that does not fit). |
| `license_required`, `license_restricted` | Your installation does not include what the call needs, or keeps this output inside the application. |
| `invalid_args`, `unknown_tool`, `bad_request`, `path_refused` | The call itself is not valid. |
| `internal` | The application could not complete the call. Its log holds the details under the incident number. |

## Troubleshooting

- **`app_unavailable` while Kirmen Studio is open**: turn on **Allow MCP
  connections** in its settings.
- **Several Kirmen Studio windows**: the one opened last answers.
- **A custom data folder**: if Kirmen Studio runs with the
  `KIRMEN_DATA_DIR` environment variable, give the server the same
  variable.

## Development

```
pip install -e .[test]
pytest
```

The tests run the server against a stand-in for the application's
endpoint (`tests/fake_endpoint.py`) through the MCP SDK's in-memory
client.

## Türkçe

Bu paket, Claude Code ve Antigravity gibi yapay zekâ yardımcılarının aynı
bilgisayarda çalışan Kirmen Studio'ya bağlanmasını sağlayan bir MCP
sunucusudur. Yardımcı proje açabilir, G-code üretebilir, analiz
hükümlerini okuyabilir, 3B görünüme bakabilir, programı ve üretim
raporunu dışa aktarabilir. Her yanıt Kirmen Studio'nun kendi hesabıdır.

Kurulum: Kirmen Studio'da **Ayarlar > Yapay zekâ araçları > MCP
bağlantısına izin ver** seçeneğini açın, sonra yardımcınıza yukarıdaki
yapılandırmayı ekleyin (Claude Code:
`claude mcp add kirmen-studio -- uvx kirmen-studio-mcp`, Antigravity:
`%USERPROFILE%\.gemini\config\mcp_config.json`). Bağlantı yalnız
bu bilgisayardan kabul edilir, anahtar yapılandırmada durmaz. MCP
bağlantısı temel üründedir. Hata metinleri iki dilde gelir
(`message_tr`).

## License

MIT, see [LICENSE](https://github.com/medinstech/kirmen-studio-mcp/blob/master/LICENSE).
