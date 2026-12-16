# run1

Peak (memory.peak): 14627 MiB; steady 270–510 s: 11694 MiB (anon 10859 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1789 | 1788 |
| exp_shadow | 1658 | 642 |
| backend | 3232 | 2441 |
| storybook | 1588 | 1029 |
| fe_tools | 1380 | 895 |
| exp_node | 1306 | 1119 |
| mcp | 194 | 157 |
| serena | 4364 | 3548 |
| wasm_build | 2232 | 0 |
| other | 1578 | 1382 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 8.0 |  |
| serena_window | 8.0 |  |
| exp_wasm_built | 8.4 | 0.20s |
| storybook_ready | 27.9 |  |
| exp_main_built | 76.4 | files=374 compiled=309 warnings=0 secs=32.90 |
| exp_node_started | 76.6 |  |
| backend_ready | 77.0 | http=200 |
| fe_wasm_built | 97.1 | 1m 28s |
| fe_shadow_started | 114.6 |  |
| fe_storybook_built | 189.3 | files=583 compiled=527 warnings=0 secs=72.03 |
| fe_main_built | 189.3 | files=1293 compiled=1273 warnings=0 secs=72.40 |
| fe_worker_built | 189.3 | files=1041 compiled=1039 warnings=0 secs=73.26 |
