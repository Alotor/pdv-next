# run0-warmup

Peak (memory.peak): 9883 MiB; steady 270–510 s: 9477 MiB (anon 8035 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3546 | 3546 |
| exp_shadow | 0 | 0 |
| backend | 3871 | 3869 |
| storybook | 0 | 0 |
| fe_tools | 1081 | 577 |
| exp_node | 0 | 0 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1981 | 0 |
| other | 519 | 504 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/ref/pdv/pdv run --ws 2 --services frontend,backend --java-opts  --clean --db penpot |
| container_running | 2.1 |  |
| tmux_session | 9.8 |  |
| setup_done | 10.0 |  |
| start_command_done | 14.0 | exit=0 |
| backend_ready | 44.6 | http=200 |
| fe_wasm_built | 61.1 | 50.73s |
| fe_shadow_started | 74.4 |  |
| fe_main_built | 119.8 | files=1292 compiled=1272 warnings=0 secs=45.74 |
| fe_worker_built | 122.0 | files=1041 compiled=1039 warnings=0 secs=46.41 |
| editor_ready | 138.3 | attempt=1 login_s=6.5 open_s=9.1 |
