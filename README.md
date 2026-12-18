<!-- mcp-name: io.github.medinstech/kirmen-studio-mcp -->

<p align="center">
  <a href="https://medinstech.com/en/kirmen/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/logo-on-dark.svg">
      <img alt="Kirmen Studio" src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/logo-on-light.svg" width="360">
    </picture>
  </a>
</p>

# kirmen-studio-mcp

[![PyPI](https://img.shields.io/pypi/v/kirmen-studio-mcp)](https://pypi.org/project/kirmen-studio-mcp/)
[![Python](https://img.shields.io/pypi/pyversions/kirmen-studio-mcp)](https://pypi.org/project/kirmen-studio-mcp/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/medinstech/kirmen-studio-mcp/blob/master/LICENSE)
[![Tests](https://github.com/medinstech/kirmen-studio-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/medinstech/kirmen-studio-mcp/actions/workflows/test.yml)

An [MCP](https://modelcontextprotocol.io) server that lets AI assistants
such as Claude Code and Antigravity work with
[Kirmen Studio](https://medinstech.com/en/kirmen/), the filament winding
application, running on the same computer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/main-window-dark.png">
    <img alt="Kirmen Studio with a pressure vessel example generated and simulated. The plug icon in the title bar shows a connected assistant." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/main-window-light.png" width="900">
  </picture>
</p>

The assistant can open a project, generate the winding program (G-code),
follow the generation, read the analysis verdicts (winding angle, coverage,
wall thickness, slip, head reach, motion), read the laminate report, look
at the 3-D view and export the program or the production report. Every
answer is what Kirmen Studio itself computed, the same numbers its windows
show.

## What you can ask

- *Open the CNG tank example, generate the program and tell me the winding
  time and the fibre length of each winding.*
- *Does the coverage pass? If not, which rows fail and why?*
- *Read the laminate report. What governs, and which inputs are still
  missing?*
- *I changed the eye standoff. Generate again and tell me whether the head
  reach still passes.*
- *Show me the 3-D view as I see it now.*
- *Export the G-code and the production report.*

The assistant answers from the tools below. It never edits the project
itself: you change values in Kirmen Studio, the assistant reads, generates
and checks.

## What the assistant reads

The same results Kirmen Studio shows in its own windows.

<table>
  <tr>
    <td align="center" width="33%"><img alt="The CNG tank in the 3-D view with the analysis panel: coverage 100%, the verdict PASS." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/gallery-coverage.png"><br>Coverage</td>
    <td align="center" width="33%"><img alt="Wall thickness map of the CNG tank in band passes and millimetres." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/gallery-thickness.png"><br>Wall thickness</td>
    <td align="center" width="33%"><img alt="Winding angle validation report of the CNG tank: every winding PASS." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/gallery-angle.png"><br>Winding angle</td>
  </tr>
</table>

## Tools

Reading:

| Tool | What it does |
|---|---|
| `status` | Kirmen Studio's state: version, what this installation includes, the open project's name, unsaved changes, generation state, whether the simulation is ready. Always answers. |
| `get_project` | The open project as it would be saved: mandrel, process values, part targets, winding plan. |
| `get_machine` | A summary of the active machine profile: name, controller family, axis letters and travels, mounted head, unreviewed fields. |
| `get_generation` | A summary of the last generated program: winding time, fibre length (in all, per winding and for the transitions between windings), warnings, the capabilities it needs, whether it is stale. Never the program text. |
| `get_analysis` | One analysis of the simulation (`angle`, `coverage`, `thickness`, `slip`, `defects`, `reach`, `motion`), as the right panel computes it: verdict, reason, key numbers, a table of at most 200 rows. |
| `get_laminate_report` | The laminate report's verdict for the open project, the governing section and the inputs not entered. |
| `get_gcode` | A page of the generated program, the text its file holds. |
| `get_view_image` | The 3-D view as you see it now (your camera and surface mode), as a PNG. |

Acting:

| Tool | What it does |
|---|---|
| `open_project` | Open a project file or a shipped example. Refused while the open project has unsaved changes. |
| `generate` | Generate the program, as the Generate button does. Returns a job. |
| `get_job` | A job's state and progress. Waits for it to end, up to a limit. A finished generation carries its summary. |
| `cancel_job` | Stop a running job, as the stop button does. |
| `export_gcode` | Write the program to a file in the MCP output folder. Never overwrites. Returns the path and the file's SHA-256. |
| `export_report_pdf` | Write the production report (PDF) to the MCP output folder. Never overwrites. |

The running application's list is the authority: the assistant sees its
descriptions and input schemas, so a newer Kirmen Studio brings its new
tools without a new version of this package.

Verdicts are `pass`, `fail`, `not_judged` (deliberately not judged) and
`not_evaluated` (an input is missing, for example the working pressure).
A result also carries `revision`: pass it back as `if_revision` to a
writing tool, which then refuses if the project changed in between.

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/architecture-on-dark.svg">
    <img alt="An AI assistant talks MCP over stdio to kirmen-studio-mcp, which connects to Kirmen Studio's local endpoint on 127.0.0.1. All three run on the same computer." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/architecture-on-light.svg" width="900">
  </picture>
</p>

The assistant starts this server as a local process and talks to it over
stdio. The server connects to Kirmen Studio's endpoint on the same
computer and forwards each call and its answer. While the application is
closed, the assistant still sees the tool list and every call answers with
what to do.

## Security model

- **Off by default.** Kirmen Studio opens its endpoint only after you turn
  on **Allow MCP connections** in its settings, and closes it when you turn
  it off.
- **This computer only.** The endpoint listens on 127.0.0.1. Nothing on
  the network can reach it.
- **A fresh key at each start.** The application writes a new key to a
  file in your user profile each time it starts. The server reads it from
  there, so your assistant's configuration holds no key and can be shared.
- **No code runs.** The tools are a fixed list. The application decides
  what each one may do and refuses the rest. There is no tool that runs a
  script or a command.
- **Files stay in one folder.** Exports go to the MCP output folder under
  new names and never overwrite a file.
- **You see it.** A plug icon in the title bar shows while an assistant is
  connected and names its last action. Click it to disconnect.
- **No other connection.** The server talks to the application and to your
  assistant, nothing else.

<p align="center">
  <img alt="Settings, General page: the Artificial intelligence tools section with Allow MCP connections turned on, the status line and the Copy the configuration and Setup steps buttons." src="https://raw.githubusercontent.com/medinstech/kirmen-studio-mcp/v0.1.0/docs/images/settings-mcp.png" width="640">
</p>

## Requirements

- Windows, with Kirmen Studio 0.6 or newer.
- **Allow MCP connections** turned on in Kirmen Studio's settings.
- [uv](https://docs.astral.sh/uv/), or Python 3.10 or newer.

The MCP connection is part of the base product.

## Set up

1. In Kirmen Studio, open **Settings > General**, find **Artificial
   intelligence tools** and turn on **Allow MCP connections**. In the same
   section **Copy the configuration** copies the entry shown below for
   Antigravity and other clients, and **Setup steps** opens this page.
2. Add the server to your assistant.

### Claude Code

```
claude mcp add kirmen-studio -- uvx kirmen-studio-mcp
```

### Antigravity

Add the server to Antigravity's MCP configuration,
`%USERPROFILE%\.gemini\config\mcp_config.json` (the file Antigravity 1.5
reads, older releases kept a copy under `.gemini\antigravity*`, which is no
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
hükümlerini ve laminat raporunu okuyabilir, 3B görünüme bakabilir,
programı ve üretim raporunu dışa aktarabilir. Her yanıt Kirmen Studio'nun
kendi hesabıdır. Projeyi yardımcı değiştirmez: değerleri siz Kirmen
Studio'da değiştirirsiniz, yardımcı okur, üretir ve denetler.

Kurulum: Kirmen Studio'da **Ayarlar > Genel > Yapay zekâ araçları**
bölümünde **MCP bağlantısına izin ver** seçeneğini açın, sonra
yardımcınıza yukarıdaki yapılandırmayı ekleyin (Claude Code:
`claude mcp add kirmen-studio -- uvx kirmen-studio-mcp`, Antigravity:
`%USERPROFILE%\.gemini\config\mcp_config.json`). Bağlantı varsayılan
olarak kapalıdır ve yalnız bu bilgisayardan kabul edilir. Anahtar
yapılandırmada durmaz, uygulama her açılışta yenisini yazar. Araçlar kod
çalıştırmaz. MCP bağlantısı temel üründedir. Hata metinleri iki dilde
gelir (`message_tr`).

## License

The code is MIT licensed, see
[LICENSE](https://github.com/medinstech/kirmen-studio-mcp/blob/master/LICENSE).

The Kirmen Studio name and logo are medinstech's trademarks and are not
covered by the MIT license.
