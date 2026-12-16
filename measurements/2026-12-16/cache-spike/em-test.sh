# Links a C++ program with render-wasm's exception and setjmp flags, then runs
# it; the system libraries it needs come from the emscripten cache.
em_dir=$(mktemp -d) && cd "$em_dir" && cat > t.cpp <<'CPP'
#include <csetjmp>
#include <cstdio>
#include <stdexcept>
static std::jmp_buf j;
int main() {
  if (!setjmp(j)) std::longjmp(j, 1);
  try { throw std::runtime_error("x"); } catch (const std::exception &e) { std::puts("ran"); }
  return 0;
}
CPP
em++ -O0 -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm t.cpp -o t.js > em.log 2>&1 && node t.js
em_rc=$?
echo "  libraries generated: $(grep -ci 'generating system' em.log)"
if [ $em_rc = 0 ]; then echo "OK   emscripten: a program links and runs"; else echo "FAIL emscripten: a program links and runs"; tail -5 em.log; fi
cd /; rm -rf "$em_dir"
(exit $em_rc)
