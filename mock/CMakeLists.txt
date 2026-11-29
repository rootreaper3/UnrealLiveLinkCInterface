# Mock Unreal Live Link C Interface shared object: same exported symbols as the UBT-built
# library, logs every call as JSON lines to $UNREAL_LIVE_LINK_MOCK_LOG. Used by the tests and CI.
add_library(UnrealLiveLinkMock SHARED UnrealLiveLinkMock.c)
target_include_directories(UnrealLiveLinkMock PRIVATE ${CMAKE_SOURCE_DIR}/include)
set_target_properties(UnrealLiveLinkMock PROPERTIES C_VISIBILITY_PRESET hidden)
install(TARGETS UnrealLiveLinkMock LIBRARY DESTINATION lib RUNTIME DESTINATION bin)
