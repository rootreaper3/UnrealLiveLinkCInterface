/**
 * Tests for the Unreal Live Link C Interface loader, run against the mock shared object.
 * Usage: test_c_api <path-to-mock-library> <log-file>
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "UnrealLiveLinkCInterfaceAPI.h"

static int Failures = 0;

#define CHECK(cond) do { if (!(cond)) { printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); Failures++; } } while (0)

static int CallbackCount = 0;
static void OnConnectionChanged(void) { CallbackCount++; }

static char *ReadFile(const char *path)
{
	FILE *f = fopen(path, "rb");
	long size;
	char *buffer;
	if (!f)
	{
		return NULL;
	}
	fseek(f, 0, SEEK_END);
	size = ftell(f);
	fseek(f, 0, SEEK_SET);
	buffer = (char *)malloc(size + 1);
	if (fread(buffer, 1, size, f) != (size_t)size)
	{
		size = 0;
	}
	buffer[size] = '\0';
	fclose(f);
	return buffer;
}

static void TestInitHelpers(void)
{
	struct UnrealLiveLink_Transform t;
	struct UnrealLiveLink_Camera camera;
	struct UnrealLiveLink_Light light;
	UnrealLiveLink_Name name;
	char longName[300];

	UnrealLiveLink_InitTransform(&t);
	/* identity quaternion is (0, 0, 0, 1); an all-zero quaternion is not a valid rotation */
	CHECK(t.rotation[0] == 0.0f && t.rotation[1] == 0.0f && t.rotation[2] == 0.0f && t.rotation[3] == 1.0f);
	CHECK(t.scale[0] == 1.0f && t.scale[1] == 1.0f && t.scale[2] == 1.0f);
	CHECK(t.translation[0] == 0.0f && t.translation[1] == 0.0f && t.translation[2] == 0.0f);

	UnrealLiveLink_InitCamera(&camera);
	CHECK(camera.transform.rotation[3] == 1.0f);
	CHECK(camera.isPerspective == 1);

	UnrealLiveLink_InitLight(&light);
	CHECK(light.transform.rotation[3] == 1.0f);
	CHECK(light.lightColor[0] == 255);

	memset(longName, 'x', sizeof(longName) - 1);
	longName[sizeof(longName) - 1] = '\0';
	UnrealLiveLink_CopyName(longName, name);
	CHECK(strlen(name) == UNREAL_LIVE_LINK_MAX_NAME_LENGTH - 1);
}

static void TestMissingLibrary(void)
{
	CHECK(UnrealLiveLink_Load("does-not-exist-libUnrealLiveLink.so") == UNREAL_LIVE_LINK_MISSING_LIB);
	CHECK(UnrealLiveLink_IsLoaded() == UNREAL_LIVE_LINK_NOT_LOADED);
}

static void TestStreaming(const char *library, const char *logPath)
{
	struct UnrealLiveLink_Bone bones[2];
	struct UnrealLiveLink_AnimationStatic skeleton;
	struct UnrealLiveLink_Transform poses[2];
	struct UnrealLiveLink_Animation frame;
	struct UnrealLiveLink_Metadata metadata;
	struct UnrealLiveLink_KeyValue kv;
	struct UnrealLiveLink_CameraStatic cameraStatic;
	struct UnrealLiveLink_Camera camera;
	UnrealLiveLink_Name propNames[1];
	struct UnrealLiveLink_Properties props;
	float propValueData[1] = { 0.5f };
	struct UnrealLiveLink_PropertyValues propValues;
	char *log;

	CHECK(UnrealLiveLink_Load(library) == UNREAL_LIVE_LINK_OK);
	CHECK(UnrealLiveLink_IsLoaded() == UNREAL_LIVE_LINK_OK);
	CHECK(UnrealLiveLink_GetVersion() == UNREAL_LIVE_LINK_API_VERSION);

	UnrealLiveLink_RegisterConnectionUpdateCallback(OnConnectionChanged);
	UnrealLiveLink_SetProviderName("StudioTest");
	CHECK(UnrealLiveLink_HasConnection() == UNREAL_LIVE_LINK_NOT_CONNECTED);
	CHECK(UnrealLiveLink_StartLiveLink() == UNREAL_LIVE_LINK_OK);
	CHECK(UnrealLiveLink_HasConnection() == UNREAL_LIVE_LINK_OK);
	CHECK(CallbackCount == 1);
	CHECK(UnrealLiveLink_AddStaticEndpoint("192.168.1.20:6666") == UNREAL_LIVE_LINK_OK);

	UnrealLiveLink_CopyName("root", bones[0].name);
	bones[0].parentIndex = -1;
	UnrealLiveLink_CopyName("pelvis", bones[1].name);
	bones[1].parentIndex = 0;
	skeleton.bones = bones;
	skeleton.boneCount = 2;

	UnrealLiveLink_CopyName("jawOpen", propNames[0]);
	props.names = propNames;
	props.nameCount = 1;
	propValues.values = propValueData;
	propValues.valueCount = 1;

	UnrealLiveLink_SetAnimationStructure("hero", &props, &skeleton);

	UnrealLiveLink_InitTransform(&poses[0]);
	UnrealLiveLink_InitTransform(&poses[1]);
	poses[1].translation[2] = 95.0f;
	frame.transforms = poses;
	frame.transformCount = 2;

	UnrealLiveLink_InitMetadata(&metadata);
	UnrealLiveLink_CopyName("take", kv.name);
	UnrealLiveLink_CopyName("sc010_tk03", kv.value);
	metadata.keyValues = &kv;
	metadata.keyValueCount = 1;
	metadata.timecode.hours = 1;
	metadata.timecode.frames = 12;
	metadata.timecode.format = UNREAL_LIVE_LINK_TIMECODE_24;

	UnrealLiveLink_UpdateAnimationFrame("hero", 0.5, &metadata, &propValues, &frame);

	UnrealLiveLink_InitCameraStatic(&cameraStatic);
	cameraStatic.isFocalLengthSupported = 1;
	UnrealLiveLink_SetCameraStructure("shotcam", NULL, &cameraStatic);
	UnrealLiveLink_InitCamera(&camera);
	camera.focalLength = 35.0f;
	UnrealLiveLink_UpdateCameraFrame("shotcam", 0.5, NULL, NULL, &camera);

	UnrealLiveLink_Unload();
	CHECK(UnrealLiveLink_IsLoaded() == UNREAL_LIVE_LINK_NOT_LOADED);
	/* function pointers are cleared on unload so stale calls can be detected */
	CHECK(UnrealLiveLink_UpdateAnimationFrame == NULL);
	CHECK(CallbackCount == 2);

	log = ReadFile(logPath);
	CHECK(log != NULL);
	if (log)
	{
		CHECK(strstr(log, "\"call\":\"SetProviderName\",\"name\":\"StudioTest\"") != NULL);
		CHECK(strstr(log, "\"endpoint\":\"192.168.1.20:6666\"") != NULL);
		CHECK(strstr(log, "\"bones\":[{\"name\":\"root\",\"parent\":-1},{\"name\":\"pelvis\",\"parent\":0}]") != NULL);
		CHECK(strstr(log, "\"properties\":[\"jawOpen\"]") != NULL);
		CHECK(strstr(log, "\"timecode\":[1,0,0,12,2]") != NULL);
		CHECK(strstr(log, "\"metadata\":{\"take\":\"sc010_tk03\"}") != NULL);
		CHECK(strstr(log, "\"values\":[0.5]") != NULL);
		CHECK(strstr(log, "\"t\":[0,0,95]") != NULL);
		CHECK(strstr(log, "\"focal_length\":35") != NULL);
		CHECK(strstr(log, "\"call\":\"Shutdown\"") != NULL);
		free(log);
	}

	/* a second load after unload works */
	CHECK(UnrealLiveLink_Load(library) == UNREAL_LIVE_LINK_OK);
	UnrealLiveLink_Unload();
}

int main(int argc, char **argv)
{
	if (argc != 3)
	{
		printf("usage: %s <mock-library> <log-file>\n", argv[0]);
		return 2;
	}
	remove(argv[2]);

	TestInitHelpers();
	TestMissingLibrary();
	TestStreaming(argv[1], argv[2]);

	if (Failures)
	{
		printf("%d check(s) failed\n", Failures);
		return 1;
	}
	printf("all C API checks passed\n");
	return 0;
}
