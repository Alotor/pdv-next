# 03-warm-head

Peak (memory.peak): 12040 MiB; steady 270–510 s: 10807 MiB (anon 10227 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3110 | 3110 |
| exp_shadow | 1651 | 1651 |
| backend | 3290 | 3227 |
| storybook | 1614 | 944 |
| fe_tools | 1036 | 622 |
| exp_node | 1282 | 1037 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 0 | 0 |
| other | 1162 | 953 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| fe_wasm_built | 5.4 | 0.15s |
| exp_wasm_built | 8.2 | 0.17s |
| storybook_ready | 20.5 |  |
| fe_shadow_started | 27.4 |  |
| exp_main_built | 40.6 | files=374 compiled=4 warnings=0 secs=13.16 |
| exp_node_started | 43.1 |  |
| backend_ready | 54.5 | http=200 |
| fe_storybook_built | 56.6 | files=583 compiled=5 warnings=0 secs=27.34 |
| fe_worker_built | 56.6 | files=1041 compiled=4 warnings=0 secs=27.52 |
| fe_main_built | 56.6 | files=1293 compiled=5 warnings=0 secs=28.17 |
| editor_ready | 74.2 | attempt=1 login_s=6.5 open_s=8.9 |
