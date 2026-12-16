# run1

Peak (memory.peak): 16775 MiB; steady 270–510 s: 13730 MiB (anon 10002 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1894 | 1868 |
| exp_shadow | 1642 | 1236 |
| backend | 3289 | 2482 |
| storybook | 1672 | 1108 |
| fe_tools | 1339 | 869 |
| exp_node | 1301 | 1132 |
| mcp | 194 | 157 |
| serena | 5012 | 3616 |
| wasm_build | 2283 | 0 |
| other | 1571 | 1378 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.4 |  |
| setup_done | 5.5 |  |
| mcp_window | 8.1 |  |
| serena_window | 8.1 |  |
| exp_wasm_built | 8.4 | 0.23s |
| storybook_ready | 18.4 |  |
| backend_ready | 70.6 | http=200 |
| exp_main_built | 73.2 | files=374 compiled=309 warnings=0 secs=29.78 |
| exp_node_started | 73.4 |  |
| fe_wasm_built | 95.9 | 1m 19s |
| fe_shadow_started | 115.1 |  |
| fe_storybook_built | 204.6 | files=583 compiled=527 warnings=0 secs=71.17 |
| fe_main_built | 204.6 | files=1293 compiled=1273 warnings=0 secs=89.26 |
| fe_worker_built | 206.7 | files=1041 compiled=1039 warnings=0 secs=91.12 |
