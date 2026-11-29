cmake_minimum_required(VERSION 3.30)

project(UnrealLiveLinkCInterface VERSION 2.2.0 DESCRIPTION "Unreal Live Link C Interface")

OPTION(BUILD_EXAMPLES "Build examples" OFF)
OPTION(BUILD_PYTHON_MODULE "Build Python Module" ON)
OPTION(BUILD_MOCK "Build the mock Live Link shared object (no Unreal Engine required)" ON)
OPTION(BUILD_TESTS "Build tests (requires BUILD_MOCK)" OFF)

ADD_SUBDIRECTORY(src)

if (BUILD_MOCK)
    ADD_SUBDIRECTORY(mock)
endif(BUILD_MOCK)

if (BUILD_TESTS)
    if (NOT BUILD_MOCK)
        message(FATAL_ERROR "BUILD_TESTS requires BUILD_MOCK=ON")
    endif()
    enable_testing()
    ADD_SUBDIRECTORY(tests)
endif(BUILD_TESTS)

if (BUILD_PYTHON_MODULE)
    ADD_SUBDIRECTORY(pyUnrealLiveLink)
endif(BUILD_PYTHON_MODULE)

if (BUILD_EXAMPLES)
    ADD_SUBDIRECTORY(examples)
endif(BUILD_EXAMPLES)


