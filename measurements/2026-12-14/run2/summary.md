# run2

Peak (memory.peak): 18589 MiB; steady 270–510 s: 15296 MiB (anon 13571 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3069 | 3068 |
| exp_shadow | 2374 | 2340 |
| backend | 3223 | 2318 |
| storybook | 1487 | 897 |
| fe_tools | 1357 | 795 |
| exp_node | 1262 | 1097 |
| mcp | 174 | 128 |
| serena | 4825 | 3376 |
| wasm_build | 2134 | 0 |
| other | 1087 | 996 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | ./manage.sh run-devenv --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.4 |  |
| exp_wasm_built | 5.5 | 0.21s |
| mcp_window | 8.0 |  |
| serena_window | 8.0 |  |
| storybook_ready | 25.5 |  |
| exp_main_built | 68.0 | files=374 compiled=309 warnings=0 secs=28.65 |
| exp_node_started | 70.8 |  |
| backend_ready | 71.1 | http=200 |
| fe_wasm_built | 89.5 | 1m 21s |
| fe_shadow_started | 106.6 |  |
| fe_storybook_built | 171.5 | files=583 compiled=527 warnings=0 secs=62.43 |
| fe_main_built | 171.5 | files=1292 compiled=1272 warnings=0 secs=62.84 |
| fe_worker_built | 171.5 | files=1041 compiled=1039 warnings=0 secs=63.32 |
| editor_ready | 189.0 | attempt=1 login_s=6.5 open_s=9.8 |
