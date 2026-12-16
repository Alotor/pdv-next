# 04-cold-head

Peak (memory.peak): 14734 MiB; steady 270–510 s: 12699 MiB (anon 12095 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3115 | 3109 |
| exp_shadow | 3430 | 3430 |
| backend | 3263 | 3215 |
| storybook | 1502 | 971 |
| fe_tools | 1164 | 692 |
| exp_node | 1279 | 1035 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2621 | 0 |
| other | 1127 | 957 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| exp_wasm_built | 5.5 | 0.16s |
| storybook_ready | 17.3 |  |
| exp_main_built | 52.5 | files=374 compiled=309 warnings=0 secs=19.41 |
| exp_node_started | 52.6 |  |
| backend_ready | 55.4 | http=200 |
| fe_wasm_built | 77.1 | 1m 03s |
| fe_shadow_started | 89.7 |  |
| fe_storybook_built | 145.1 | files=583 compiled=527 warnings=0 secs=54.61 |
| fe_main_built | 145.1 | files=1293 compiled=1273 warnings=0 secs=54.95 |
| fe_worker_built | 147.2 | files=1041 compiled=1039 warnings=0 secs=55.65 |
| editor_ready | 164.9 | attempt=1 login_s=6.4 open_s=9.9 |
