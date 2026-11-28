cmake_minimum_required(VERSION 3.20)

set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_VERSION 1)

# MRS 自带的 RISC-V GCC 12.2.0
set(TOOLCHAIN_DIR "/usr/share/MRS3/MRS-linux-x64/resources/app/resources/linux/components/WCH/Toolchain/RISC-V Embedded GCC12/bin")
set(CMAKE_C_COMPILER   "${TOOLCHAIN_DIR}/riscv-wch-elf-gcc")
set(CMAKE_CXX_COMPILER "${TOOLCHAIN_DIR}/riscv-wch-elf-g++")
set(CMAKE_ASM_COMPILER "${TOOLCHAIN_DIR}/riscv-wch-elf-gcc")
set(CMAKE_AR           "${TOOLCHAIN_DIR}/riscv-wch-elf-ar")
set(CMAKE_OBJCOPY      "${TOOLCHAIN_DIR}/riscv-wch-elf-objcopy")
set(CMAKE_OBJDUMP      "${TOOLCHAIN_DIR}/riscv-wch-elf-objdump")
set(CMAKE_SIZE         "${TOOLCHAIN_DIR}/riscv-wch-elf-size")
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

project(XHub-DAP C ASM)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

set(LINKER_SCRIPT "${CMAKE_SOURCE_DIR}/LD/Link.ld")

add_compile_options(
        -march=rv32imac_zicsr -mabi=ilp32
        -msmall-data-limit=8 -msave-restore
        -Os -g
        -ffunction-sections -fdata-sections -fno-common
        -fsigned-char -fmessage-length=0
        -Wunused -Wuninitialized
)

include_directories(
        Core
        Debug
        Peripheral/inc
        User
        Middlewares/CherryUSB/class/cdc
        Middlewares/CherryUSB/class/msc
        Middlewares/CherryUSB/common
        Middlewares/CherryUSB/core
        Middlewares/CherryUSB/port/ch32
        Middlewares/CherryRB
        Middlewares/CherryDAP
        Middlewares/CherryDAP/DAP/Include
        BSP/swd/DAPHost
)

file(GLOB_RECURSE SOURCES
        "Core/core_riscv.c"
        "Debug/debug.c"
        "Peripheral/src/*.c"
        "Startup/startup_ch32v30x_D8C.S"
        "User/*.c"
        "Middlewares/CherryUSB/class/cdc/usbd_cdc.c"
        "Middlewares/CherryUSB/core/usbd_core.c"
        "Middlewares/CherryUSB/port/ch32/usb_dc_usbhs.c"
        "Middlewares/CherryRB/chry_ringbuffer.c"
        "BSP/swd/DAPHost/swd_host.c"
        "Middlewares/CherryDAP/DAP/Source/*.c"
        "Middlewares/CherryDAP/dap_main.c"
)

add_executable(${PROJECT_NAME}.elf ${SOURCES})

target_link_options(${PROJECT_NAME}.elf PRIVATE
        -march=rv32imac_zicsr -mabi=ilp32
        -T${LINKER_SCRIPT}
        -nostartfiles
        -Wl,--gc-sections
        -Wl,--print-memory-usage
        -Wl,-Map=${PROJECT_NAME}.map
        --specs=nano.specs --specs=nosys.specs
)

add_custom_command(TARGET ${PROJECT_NAME}.elf POST_BUILD
        COMMAND ${CMAKE_OBJCOPY} -Oihex $<TARGET_FILE:${PROJECT_NAME}.elf> ${PROJECT_NAME}.hex
        COMMAND ${CMAKE_OBJCOPY} -Obinary $<TARGET_FILE:${PROJECT_NAME}.elf> ${PROJECT_NAME}.bin
        COMMAND ${CMAKE_SIZE} $<TARGET_FILE:${PROJECT_NAME}.elf>
)
