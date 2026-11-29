add_executable(test_c_api test_c_api.c)
target_link_libraries(test_c_api UnrealLiveLinkCInterfaceAPI ${CMAKE_DL_LIBS})

# the mock log is passed via the environment, matching how studio tools use the mock
add_test(NAME c_api
    COMMAND test_c_api $<TARGET_FILE:UnrealLiveLinkMock> ${CMAKE_CURRENT_BINARY_DIR}/c_api_calls.jsonl)
set_tests_properties(c_api PROPERTIES
    ENVIRONMENT "UNREAL_LIVE_LINK_MOCK_LOG=${CMAKE_CURRENT_BINARY_DIR}/c_api_calls.jsonl")
