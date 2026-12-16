# run1

Peak (memory.peak): 16767 MiB; steady 270–510 s: 13915 MiB (anon 11766 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1778 | 1777 |
| exp_shadow | 1340 | 1334 |
| backend | 3288 | 2530 |
| storybook | 1593 | 1064 |
| fe_tools | 1383 | 870 |
| exp_node | 1303 | 1125 |
| mcp | 194 | 157 |
| serena | 4925 | 3674 |
| wasm_build | 2164 | 0 |
| other | 1563 | 1376 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.5 |  |
| setup_done | 5.7 |  |
| mcp_window | 8.4 |  |
| serena_window | 8.4 |  |
| exp_wasm_built | 8.6 | 0.29s |
| storybook_ready | 18.6 |  |
| exp_main_built | 66.7 | files=374 compiled=309 warnings=0 secs=24.57 |
| exp_node_started | 66.8 |  |
| backend_ready | 70.0 | http=200 |
| fe_wasm_built | 97.2 | 1m 17s |
| fe_shadow_started | 114.4 |  |
| fe_storybook_built | 179.0 | files=583 compiled=527 warnings=0 secs=64.29 |
| fe_main_built | 179.0 | files=1293 compiled=1273 warnings=0 secs=64.81 |
| fe_worker_built | 181.1 | files=1041 compiled=1039 warnings=0 secs=65.54 |
