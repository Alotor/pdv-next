# run2

Peak (memory.peak): 21523 MiB; steady 270–510 s: 19901 MiB (anon 17204 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 4753 | 4752 |
| exp_shadow | 2531 | 2495 |
| backend | 3318 | 2446 |
| storybook | 1550 | 1008 |
| fe_tools | 1377 | 857 |
| exp_node | 1311 | 1131 |
| mcp | 299 | 153 |
| serena | 5109 | 5108 |
| wasm_build | 2403 | 0 |
| other | 1320 | 1311 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 4.2 |  |
| start_command_done | 6.0 | exit=0 |
| tmux_session | 7.5 |  |
| setup_done | 7.6 |  |
| mcp_window | 10.2 |  |
| serena_window | 10.2 |  |
| exp_wasm_built | 10.5 | 0.30s |
| storybook_ready | 21.6 |  |
| exp_main_built | 64.0 | files=374 compiled=309 warnings=0 secs=22.40 |
| exp_node_started | 64.1 |  |
| backend_ready | 64.3 | http=200 |
| fe_wasm_built | 93.4 | 1m 10s |
| fe_shadow_started | 108.3 |  |
| fe_storybook_built | 168.6 | files=583 compiled=527 warnings=0 secs=58.37 |
| fe_main_built | 168.6 | files=1293 compiled=1273 warnings=0 secs=58.71 |
| fe_worker_built | 168.6 | files=1041 compiled=1039 warnings=0 secs=59.28 |
| editor_ready | 186.9 | attempt=1 login_s=6.8 open_s=9.2 |
