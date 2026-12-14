# run2

Peak (memory.peak): 9741 MiB; steady 270–510 s: 9287 MiB (anon 7913 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3548 | 3536 |
| exp_shadow | 0 | 0 |
| backend | 3759 | 3756 |
| storybook | 0 | 0 |
| fe_tools | 1049 | 578 |
| exp_node | 0 | 0 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1988 | 0 |
| other | 697 | 500 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/ref/pdv/pdv run --ws 2 --services frontend,backend --java-opts  --clean --db penpot |
| container_running | 2.1 |  |
| tmux_session | 7.5 |  |
| setup_done | 9.8 |  |
| start_command_done | 13.0 | exit=0 |
| backend_ready | 44.7 | http=200 |
| fe_wasm_built | 58.7 | 49.12s |
| fe_shadow_started | 72.1 |  |
| fe_main_built | 117.2 | files=1292 compiled=1272 warnings=0 secs=44.57 |
| fe_worker_built | 119.4 | files=1041 compiled=1039 warnings=0 secs=45.17 |
| editor_ready | 136.1 | attempt=1 login_s=6.2 open_s=9.2 |
