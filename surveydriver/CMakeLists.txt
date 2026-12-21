cmake_minimum_required(VERSION 3.16)
project(surveydriver VERSION 1.3.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(WIN32)
    add_compile_definitions(_WIN32_WINNT=0x0601)
    set(PLATFORM_LIBS ws2_32)
endif()

# ── HDF5 (via vcpkg — CONFIG mode) ───────────────────────────────────────────
find_package(HDF5 CONFIG REQUIRED)

set(SOURCES
    src/main.cpp
    src/stdbin_parser.cpp
    src/stdbin_thread.cpp
    src/nav_ipc_server.cpp
    src/bth0_parser.cpp
    src/sth0_parser.cpp
    src/truepix_assembler.cpp
    src/acoustic_assembler.cpp
    src/r2sonic_receiver.cpp
    src/bathy_ipc_server.cpp
    src/dtm_accumulator.cpp
    src/truepix_ipc_server.cpp
    src/acoustic_ipc_server.cpp
    src/raw_writer.cpp
    src/control_channel.cpp
    src/hdf5_writer.cpp
    src/mqtt_sensor_receiver.cpp
)

add_executable(surveydriver ${SOURCES})
target_include_directories(surveydriver PRIVATE src)
target_link_libraries(surveydriver PRIVATE hdf5::hdf5-shared ${PLATFORM_LIBS})

if(MSVC)
    target_compile_options(surveydriver PRIVATE /W4 /wd4100)
else()
    target_compile_options(surveydriver PRIVATE -Wall -Wextra -Wno-unused-parameter)
endif()
