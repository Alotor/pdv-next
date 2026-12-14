# run0-warmup

Peak (memory.peak): 18601 MiB; steady 270–510 s: 16098 MiB (anon 14722 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3541 | 3526 |
| exp_shadow | 2378 | 2342 |
| backend | 3244 | 2492 |
| storybook | 2304 | 1775 |
| fe_tools | 1260 | 774 |
| exp_node | 1276 | 1035 |
| mcp | 295 | 127 |
| serena | 4130 | 3109 |
| wasm_build | 1966 | 0 |
| other | 1409 | 952 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | ./manage.sh run-devenv --ws 2 --agentic |
| editor_probe_skipped | 0.0 | no credentials or --file-url |
| container_running | 4.3 |  |
| start_command_done | 6.0 | exit=0 |
| tmux_session | 7.7 |  |
| setup_done | 33.7 |  |
| mcp_window | 40.0 |  |
| serena_window | 40.0 |  |
| storybook_ready | 52.3 |  |
| backend_ready | 91.6 | http=200 |
| exp_wasm_built | 100.6 | 1m 06s |
| fe_wasm_built | 142.7 | 42.12s |
| exp_main_built | 152.5 | files=374 compiled=309 warnings=0 secs=22.48 |
| exp_node_started | 154.7 |  |
| fe_shadow_started | 171.7 |  |
| fe_storybook_built | 229.6 | files=583 compiled=527 warnings=0 secs=58.23 |
| fe_main_built | 229.6 | files=1292 compiled=1272 warnings=0 secs=58.52 |
| fe_worker_built | 231.7 | files=1041 compiled=1039 warnings=0 secs=59.22 |
