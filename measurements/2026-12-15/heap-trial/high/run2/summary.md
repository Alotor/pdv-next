# run2

Peak (memory.peak): 15797 MiB; steady 270–510 s: 14228 MiB (anon 12060 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2906 | 2905 |
| exp_shadow | 1367 | 1367 |
| backend | 2128 | 1612 |
| storybook | 1672 | 1033 |
| fe_tools | 1325 | 876 |
| exp_node | 1288 | 1123 |
| mcp | 194 | 157 |
| serena | 4594 | 3735 |
| wasm_build | 2684 | 0 |
| other | 1413 | 1402 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.2 | 0.22s |
| storybook_ready | 17.4 |  |
| exp_main_built | 59.6 | files=374 compiled=309 warnings=0 secs=21.56 |
| exp_node_started | 61.9 |  |
| backend_ready | 62.1 | http=200 |
| fe_wasm_built | 93.0 | 1m 10s |
| fe_shadow_started | 107.9 |  |
| fe_storybook_built | 165.1 | files=583 compiled=527 warnings=0 secs=48.77 |
| fe_main_built | 165.1 | files=1293 compiled=1273 warnings=0 secs=56.77 |
| fe_worker_built | 165.1 | files=1041 compiled=1039 warnings=0 secs=57.59 |
| editor_ready | 183.1 | attempt=1 login_s=6.5 open_s=9.9 |
