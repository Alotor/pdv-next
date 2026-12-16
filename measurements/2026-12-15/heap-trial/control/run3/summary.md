# run3

Peak (memory.peak): 20820 MiB; steady 270–510 s: 18185 MiB (anon 16000 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3609 | 3566 |
| exp_shadow | 3654 | 3618 |
| backend | 3321 | 2425 |
| storybook | 1527 | 1003 |
| fe_tools | 1399 | 856 |
| exp_node | 1272 | 1126 |
| mcp | 194 | 157 |
| serena | 5190 | 3988 |
| wasm_build | 2551 | 0 |
| other | 1489 | 1321 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.8 |  |
| serena_window | 7.8 |  |
| exp_wasm_built | 8.1 | 0.19s |
| storybook_ready | 17.9 |  |
| exp_main_built | 60.1 | files=374 compiled=309 warnings=0 secs=22.26 |
| exp_node_started | 60.3 |  |
| backend_ready | 60.8 | http=200 |
| fe_wasm_built | 85.3 | 1m 08s |
| fe_shadow_started | 100.2 |  |
| fe_storybook_built | 157.5 | files=583 compiled=527 warnings=0 secs=54.78 |
| fe_main_built | 157.5 | files=1293 compiled=1273 warnings=0 secs=55.09 |
| fe_worker_built | 157.5 | files=1041 compiled=1039 warnings=0 secs=55.59 |
| editor_ready | 173.6 | attempt=1 login_s=6.3 open_s=8.6 |
