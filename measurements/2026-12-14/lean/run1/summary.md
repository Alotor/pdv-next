# run1

Peak (memory.peak): 8249 MiB; steady 270–510 s: 7858 MiB (anon 6418 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3553 | 3542 |
| exp_shadow | 0 | 0 |
| backend | 2264 | 2262 |
| storybook | 0 | 0 |
| fe_tools | 1058 | 572 |
| exp_node | 3 | 0 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1951 | 0 |
| other | 508 | 499 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/ref/pdv/pdv run --ws 2 --services frontend,backend --java-opts  --clean --db penpot |
| container_running | 2.1 |  |
| tmux_session | 9.8 |  |
| setup_done | 10.0 |  |
| start_command_done | 14.0 | exit=0 |
| backend_ready | 45.1 | http=200 |
| fe_wasm_built | 61.4 | 51.31s |
| fe_shadow_started | 74.7 |  |
| fe_main_built | 119.1 | files=1292 compiled=1272 warnings=0 secs=43.54 |
| fe_worker_built | 119.1 | files=1041 compiled=1039 warnings=0 secs=44.02 |
| editor_ready | 136.0 | attempt=1 login_s=6.2 open_s=9.1 |
