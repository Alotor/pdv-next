# run1

Peak (memory.peak): 15609 MiB; steady 270–510 s: 13501 MiB (anon 11394 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1787 | 1787 |
| exp_shadow | 1325 | 1325 |
| backend | 3268 | 2325 |
| storybook | 1627 | 1051 |
| fe_tools | 1380 | 876 |
| exp_node | 1301 | 1121 |
| mcp | 194 | 157 |
| serena | 4396 | 3513 |
| wasm_build | 1937 | 0 |
| other | 1390 | 1383 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.4 |  |
| setup_done | 5.4 |  |
| mcp_window | 8.0 |  |
| serena_window | 8.0 |  |
| exp_wasm_built | 8.2 | 0.19s |
| storybook_ready | 17.2 |  |
| exp_main_built | 59.6 | files=374 compiled=309 warnings=0 secs=21.23 |
| exp_node_started | 59.7 |  |
| backend_ready | 60.0 | http=200 |
| fe_wasm_built | 90.9 | 1m 11s |
| fe_shadow_started | 105.7 |  |
| fe_storybook_built | 168.7 | files=583 compiled=527 warnings=0 secs=61.78 |
| fe_main_built | 168.7 | files=1293 compiled=1273 warnings=0 secs=62.17 |
| fe_worker_built | 170.7 | files=1041 compiled=1039 warnings=0 secs=63.05 |
