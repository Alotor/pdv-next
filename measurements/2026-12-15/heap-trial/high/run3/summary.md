# run3

Peak (memory.peak): 16044 MiB; steady 270–510 s: 14400 MiB (anon 12222 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3170 | 3169 |
| exp_shadow | 1335 | 1334 |
| backend | 2179 | 1876 |
| storybook | 1542 | 1000 |
| fe_tools | 1376 | 855 |
| exp_node | 1290 | 1129 |
| mcp | 190 | 154 |
| serena | 4551 | 3457 |
| wasm_build | 2412 | 0 |
| other | 1563 | 1401 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.8 |  |
| serena_window | 7.8 |  |
| exp_wasm_built | 8.1 | 0.20s |
| storybook_ready | 17.3 |  |
| exp_main_built | 60.1 | files=374 compiled=309 warnings=0 secs=22.15 |
| exp_node_started | 60.3 |  |
| backend_ready | 65.6 | http=200 |
| fe_wasm_built | 85.6 | 1m 09s |
| fe_shadow_started | 100.5 |  |
| fe_storybook_built | 158.2 | files=583 compiled=527 warnings=0 secs=56.71 |
| fe_main_built | 160.3 | files=1293 compiled=1273 warnings=0 secs=57.05 |
| fe_worker_built | 160.3 | files=1041 compiled=1039 warnings=0 secs=57.72 |
| editor_ready | 177.1 | attempt=1 login_s=5.7 open_s=8.9 |
