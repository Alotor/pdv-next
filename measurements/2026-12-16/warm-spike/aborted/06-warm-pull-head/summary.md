# 06-warm-pull-head

Peak (memory.peak): 15135 MiB; steady 270–510 s: 12831 MiB (anon 11824 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 4267 | 4244 |
| exp_shadow | 2084 | 2084 |
| backend | 3283 | 3235 |
| storybook | 1760 | 938 |
| fe_tools | 1186 | 653 |
| exp_node | 1291 | 1038 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1535 | 0 |
| other | 1260 | 947 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| storybook_ready | 16.4 |  |
| fe_wasm_built | 33.7 | 27.88s |
| exp_wasm_built | 39.0 | 5.14s |
| backend_ready | 56.3 | http=200 |
| fe_shadow_started | 58.5 |  |
| exp_main_built | 78.9 | files=374 compiled=98 warnings=0 secs=18.77 |
| exp_node_started | 81.5 |  |
| fe_storybook_built | 110.1 | files=583 compiled=199 warnings=0 secs=51.00 |
| fe_worker_built | 110.1 | files=1041 compiled=166 warnings=0 secs=51.20 |
| fe_main_built | 112.2 | files=1293 compiled=777 warnings=0 secs=52.38 |
| editor_ready | 129.8 | attempt=1 login_s=6.1 open_s=9.0 |
