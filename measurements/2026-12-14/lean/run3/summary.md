# run3

Peak (memory.peak): 8923 MiB; steady 270–510 s: 8479 MiB (anon 7320 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3511 | 3499 |
| exp_shadow | 0 | 0 |
| backend | 3231 | 3207 |
| storybook | 0 | 0 |
| fe_tools | 1049 | 574 |
| exp_node | 0 | 0 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1855 | 0 |
| other | 694 | 499 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/ref/pdv/pdv run --ws 2 --services frontend,backend --java-opts  --clean --db penpot |
| container_running | 2.1 |  |
| tmux_session | 9.8 |  |
| setup_done | 10.0 |  |
| start_command_done | 14.0 | exit=0 |
| backend_ready | 42.2 | http=200 |
| fe_wasm_built | 56.3 | 46.90s |
| fe_shadow_started | 69.5 |  |
| fe_main_built | 114.0 | files=1292 compiled=1272 warnings=0 secs=43.73 |
| fe_worker_built | 116.2 | files=1041 compiled=1039 warnings=0 secs=44.31 |
| editor_ready | 133.8 | attempt=1 login_s=5.8 open_s=9.3 |
