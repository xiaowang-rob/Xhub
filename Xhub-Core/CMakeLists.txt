cmake_minimum_required(VERSION 3.20)
project(Xhub-Core C ASM)

# 1. 强制指定 Cortex-M3 编译参数 (直接写完整字符串，不要用列表)
set(CMAKE_C_FLAGS "-mcpu=cortex-m3 -mthumb -mfloat-abi=soft -Os -g3 -Wall -Wextra -ffunction-sections -fdata-sections" CACHE STRING "C Compiler options" FORCE)
set(CMAKE_ASM_FLAGS "-mcpu=cortex-m3 -mthumb -mfloat-abi=soft -g3" CACHE STRING "ASM Compiler options" FORCE)

# 2. 自动扫描所有的源文件
file(GLOB_RECURSE SOURCES CONFIGURE_DEPENDS
        "User/*.c"
        "Core/*.c"
        "Debug/*.c"
        "Peripheral/src/*.c"
)

# 3. 添加启动文件
set(STARTUP_FILE "Startup/startup_ch32f20x_D6.S")
list(APPEND SOURCES ${STARTUP_FILE})

# 3.1 TinyUSB (0.21.0) + BSP USB
set(TINYUSB_SRC "${CMAKE_SOURCE_DIR}/Middlewares/tinyusb/src")
list(APPEND SOURCES
        "BSP/usb/bsp_usb.c"
        "BSP/usb/bsp_usb_vendor.c"
        "${TINYUSB_SRC}/tusb.c"
        "${TINYUSB_SRC}/common/tusb_fifo.c"
        "${TINYUSB_SRC}/device/usbd.c"
        "${TINYUSB_SRC}/class/vendor/vendor_device.c"
        "${TINYUSB_SRC}/portable/wch/dcd_ch32_usbfs.c"
)

# 4. 生成可执行文件
add_executable(${PROJECT_NAME} ${SOURCES})

# 5. 设置头文件搜索路径
target_include_directories(${PROJECT_NAME} PRIVATE
        User
        Core
        Debug
        Peripheral/inc
        BSP/usb
        ${TINYUSB_SRC}
)

# 6. 添加芯片宏定义
target_compile_definitions(${PROJECT_NAME} PRIVATE
        CH32F20x_D6
        USE_STDPERIPH_DRIVER
)

# 7. 配置链接脚本
set(LINKER_SCRIPT "${CMAKE_SOURCE_DIR}/LD/CH32F203CBT6.ld")
target_link_options(${PROJECT_NAME} PRIVATE
        "-T${LINKER_SCRIPT}"
        "-Wl,--gc-sections"
        "-Wl,-Map=${PROJECT_NAME}.map"
        "-nostartfiles"
        "--specs=nano.specs"
        "--specs=nosys.specs"
)
