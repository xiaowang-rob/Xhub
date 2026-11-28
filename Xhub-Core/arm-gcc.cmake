# arm-gcc.cmake
set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)

# 强制锁定使用 MRS3 的 ARM 编译器
set(TOOLCHAIN_DIR "/usr/share/MRS3/MRS-linux-x64/resources/app/resources/linux/components/WCH/Toolchain/arm-none-eabi-gcc/bin")

set(CMAKE_C_COMPILER   "${TOOLCHAIN_DIR}/arm-none-eabi-gcc")
set(CMAKE_CXX_COMPILER "${TOOLCHAIN_DIR}/arm-none-eabi-g++")
set(CMAKE_ASM_COMPILER "${TOOLCHAIN_DIR}/arm-none-eabi-gcc")

# 必须加上，防止 CMake 试编译时报错
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
