# run1

Peak (memory.peak): 15414 MiB; steady 270–510 s: 12083 MiB (anon 10803 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1790 | 1625 |
| exp_shadow | 1656 | 634 |
| backend | 3275 | 2361 |
| storybook | 1539 | 1076 |
| fe_tools | 1383 | 860 |
| exp_node | 1283 | 1123 |
| mcp | 194 | 158 |
| serena | 5654 | 3733 |
| wasm_build | 2731 | 0 |
| other | 1570 | 1378 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 3.3 |  |
| start_command_done | 5.0 | exit=0 |
| tmux_session | 6.6 |  |
| setup_done | 6.7 |  |
| mcp_window | 9.4 |  |
| serena_window | 9.4 |  |
| exp_wasm_built | 9.8 | 0.22s |
| storybook_ready | 23.2 |  |
| backend_ready | 66.8 | http=200 |
| exp_main_built | 69.2 | files=374 compiled=309 warnings=0 secs=27.14 |
| exp_node_started | 71.8 |  |
| fe_wasm_built | 96.5 | 1m 14s |
| fe_shadow_started | 111.3 |  |
| fe_storybook_built | 213.4 | files=583 compiled=527 warnings=0 secs=97.74 |
| fe_main_built | 213.4 | files=1293 compiled=1273 warnings=0 secs=99.24 |
| fe_worker_built | 213.4 | files=1041 compiled=1039 warnings=0 secs=100.54 |
