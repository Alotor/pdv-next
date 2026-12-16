# 05-cold-b

Peak (memory.peak): 15924 MiB; steady 270–510 s: 13445 MiB (anon 12457 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3517 | 3501 |
| exp_shadow | 2665 | 2663 |
| backend | 3345 | 3265 |
| storybook | 2338 | 1782 |
| fe_tools | 1246 | 625 |
| exp_node | 1310 | 1039 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2647 | 0 |
| other | 1043 | 603 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 11.8 |  |
| storybook_ready | 22.0 |  |
| exp_wasm_built | 47.3 | 32.28s |
| backend_ready | 62.2 | http=200 |
| fe_wasm_built | 85.2 | 37.07s |
| exp_main_built | 90.0 | files=372 compiled=307 warnings=0 secs=18.79 |
| exp_node_started | 92.2 |  |
| fe_shadow_started | 104.8 |  |
| fe_storybook_built | 164.1 | files=583 compiled=527 warnings=0 secs=57.50 |
| fe_main_built | 164.1 | files=1292 compiled=1272 warnings=0 secs=57.84 |
| fe_worker_built | 164.1 | files=1041 compiled=1039 warnings=0 secs=58.50 |
| editor_ready | 180.4 | attempt=1 login_s=6.8 open_s=9.0 |
