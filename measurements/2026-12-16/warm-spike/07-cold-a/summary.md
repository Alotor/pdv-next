# 07-cold-a

Peak (memory.peak): 15634 MiB; steady 270–510 s: 14632 MiB (anon 12372 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3498 | 3498 |
| exp_shadow | 2561 | 2561 |
| backend | 3284 | 3202 |
| storybook | 2339 | 1826 |
| fe_tools | 1108 | 655 |
| exp_node | 1292 | 1042 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2443 | 0 |
| other | 614 | 610 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 11.8 |  |
| storybook_ready | 20.3 |  |
| exp_wasm_built | 42.7 | 30.81s |
| backend_ready | 62.2 | http=200 |
| fe_wasm_built | 80.3 | 36.79s |
| exp_main_built | 87.5 | files=372 compiled=307 warnings=0 secs=18.94 |
| exp_node_started | 89.8 |  |
| fe_shadow_started | 102.4 |  |
| fe_storybook_built | 159.2 | files=583 compiled=527 warnings=0 secs=57.54 |
| fe_main_built | 161.3 | files=1291 compiled=1271 warnings=0 secs=57.88 |
| fe_worker_built | 161.3 | files=1041 compiled=1039 warnings=0 secs=58.48 |
| editor_ready | 177.7 | attempt=1 login_s=6.3 open_s=8.8 |
