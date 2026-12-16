# Loaded through CMAKE_USER_MAKE_RULES_OVERRIDE (cmake/toolchain-coral-aarch64.cmake).
#
# The system headers the compiler reads exist only inside the builder image. With -MD they
# would go into the dependency files, and Ninja would rebuild everything on every run because
# it cannot find them on the host. -MMD leaves out the system headers; headers in the
# repository are still tracked.
foreach(lang C CXX ASM)
    set(CMAKE_DEPFILE_FLAGS_${lang} "-MMD -MT <DEP_TARGET> -MF <DEP_FILE>")
endforeach()
