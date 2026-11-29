/**
 * Mock Unreal Live Link C Interface shared object.
 *
 * Exports the same symbols as the UBT-built UnrealLiveLinkCInterface library, but instead of
 * talking to the Unreal Message Bus it writes one JSON object per call to the file named by the
 * UNREAL_LIVE_LINK_MOCK_LOG environment variable (nothing is written when it is unset).
 *
 * Use it to develop, test and run CI for studio tools without an Unreal Engine source build:
 *
 *     UNREAL_LIVE_LINK_MOCK_LOG=calls.jsonl ./my_tool --live-link-library ./libUnrealLiveLinkMock.so
 *
 * Released under the same MIT license as the rest of this repository.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "UnrealLiveLinkCInterfaceTypes.h"

#ifdef _WIN32
#define MOCK_API __declspec(dllexport)
#else
#define MOCK_API __attribute__((visibility("default")))
#endif

static FILE *MockLog = NULL;
static int MockStarted = 0;
static void (*MockConnectionCallback)(void) = NULL;

static void MockWriteString(const char *s)
{
	fputc('"', MockLog);
	for (; s && *s; s++)
	{
		if (*s == '"' || *s == '\\')
		{
			fputc('\\', MockLog);
			fputc(*s, MockLog);
		}
		else if ((unsigned char)*s < 0x20)
		{
			fprintf(MockLog, "\\u%04x", (unsigned char)*s);
		}
		else
		{
			fputc(*s, MockLog);
		}
	}
	fputc('"', MockLog);
}

static void MockBegin(const char *call, const char *subject)
{
	if (!MockLog)
	{
		return;
	}
	fprintf(MockLog, "{\"call\":");
	MockWriteString(call);
	if (subject)
	{
		fprintf(MockLog, ",\"subject\":");
		MockWriteString(subject);
	}
}

static void MockEnd(void)
{
	if (!MockLog)
	{
		return;
	}
	fprintf(MockLog, "}\n");
	fflush(MockLog);
}

static void MockFloats(const char *key, const float *values, int count)
{
	int i;
	fprintf(MockLog, ",\"%s\":[", key);
	for (i = 0; i < count; i++)
	{
		fprintf(MockLog, "%s%.9g", i ? "," : "", values[i]);
	}
	fputc(']', MockLog);
}

static void MockTransform(const char *key, const struct UnrealLiveLink_Transform *t)
{
	fprintf(MockLog, ",\"%s\":{\"r\":[%.9g,%.9g,%.9g,%.9g],\"t\":[%.9g,%.9g,%.9g],\"s\":[%.9g,%.9g,%.9g]}", key,
		t->rotation[0], t->rotation[1], t->rotation[2], t->rotation[3],
		t->translation[0], t->translation[1], t->translation[2],
		t->scale[0], t->scale[1], t->scale[2]);
}

static void MockProperties(const struct UnrealLiveLink_Properties *properties)
{
	int i;
	fprintf(MockLog, ",\"properties\":[");
	if (properties)
	{
		for (i = 0; i < properties->nameCount; i++)
		{
			if (i)
			{
				fputc(',', MockLog);
			}
			MockWriteString(properties->names[i]);
		}
	}
	fputc(']', MockLog);
}

static void MockFrameCommon(const double worldTime, const struct UnrealLiveLink_Metadata *metadata,
	const struct UnrealLiveLink_PropertyValues *propValues)
{
	int i;
	fprintf(MockLog, ",\"world_time\":%.17g", worldTime);
	if (metadata)
	{
		fprintf(MockLog, ",\"timecode\":[%d,%d,%d,%d,%d]", metadata->timecode.hours, metadata->timecode.minutes,
			metadata->timecode.seconds, metadata->timecode.frames, (int)metadata->timecode.format);
		fprintf(MockLog, ",\"metadata\":{");
		for (i = 0; i < metadata->keyValueCount; i++)
		{
			if (i)
			{
				fputc(',', MockLog);
			}
			MockWriteString(metadata->keyValues[i].name);
			fputc(':', MockLog);
			MockWriteString(metadata->keyValues[i].value);
		}
		fputc('}', MockLog);
	}
	if (propValues)
	{
		MockFloats("values", propValues->values, propValues->valueCount);
	}
}

MOCK_API void UnrealLiveLink_Initialize(void)
{
	const char *path = getenv("UNREAL_LIVE_LINK_MOCK_LOG");
	if (path && *path && !MockLog)
	{
		MockLog = fopen(path, "a");
	}
	MockBegin("Initialize", NULL);
	MockEnd();
}

MOCK_API void UnrealLiveLink_Shutdown(void)
{
	MockBegin("Shutdown", NULL);
	MockEnd();
	if (MockLog)
	{
		fclose(MockLog);
		MockLog = NULL;
	}
	MockStarted = 0;
	MockConnectionCallback = NULL;
}

MOCK_API int UnrealLiveLink_GetVersion(void)
{
	return UNREAL_LIVE_LINK_API_VERSION;
}

MOCK_API void UnrealLiveLink_SetProviderName(const char *providerName)
{
	MockBegin("SetProviderName", NULL);
	if (MockLog)
	{
		fprintf(MockLog, ",\"name\":");
		MockWriteString(providerName);
	}
	MockEnd();
}

MOCK_API int UnrealLiveLink_StartLiveLink(void)
{
	MockStarted = 1;
	MockBegin("StartLiveLink", NULL);
	MockEnd();
	if (MockConnectionCallback)
	{
		MockConnectionCallback();
	}
	return UNREAL_LIVE_LINK_OK;
}

MOCK_API int UnrealLiveLink_StopLiveLink(void)
{
	int wasStarted = MockStarted;
	MockStarted = 0;
	MockBegin("StopLiveLink", NULL);
	MockEnd();
	if (wasStarted && MockConnectionCallback)
	{
		MockConnectionCallback();
	}
	return UNREAL_LIVE_LINK_OK;
}

static void MockEndpoint(const char *call, const char *endpoint)
{
	MockBegin(call, NULL);
	if (MockLog)
	{
		fprintf(MockLog, ",\"endpoint\":");
		MockWriteString(endpoint);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_SetUnicastEndpoint(const char *endpoint)
{
	MockEndpoint("SetUnicastEndpoint", endpoint);
}

MOCK_API int UnrealLiveLink_AddStaticEndpoint(const char *endpoint)
{
	MockEndpoint("AddStaticEndpoint", endpoint);
	return UNREAL_LIVE_LINK_OK;
}

MOCK_API int UnrealLiveLink_RemoveStaticEndpoint(const char *endpoint)
{
	MockEndpoint("RemoveStaticEndpoint", endpoint);
	return UNREAL_LIVE_LINK_OK;
}

MOCK_API void UnrealLiveLink_RegisterConnectionUpdateCallback(void (*callback)(void))
{
	MockConnectionCallback = callback;
}

/* the mock reports a connection while Live Link is started */
MOCK_API int UnrealLiveLink_HasConnection(void)
{
	return MockStarted ? UNREAL_LIVE_LINK_OK : UNREAL_LIVE_LINK_NOT_CONNECTED;
}

MOCK_API void UnrealLiveLink_SetBasicStructure(const char *subjectName, const struct UnrealLiveLink_Properties *properties)
{
	MockBegin("SetBasicStructure", subjectName);
	if (MockLog)
	{
		MockProperties(properties);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_UpdateBasicFrame(const char *subjectName, const double worldTime,
	const struct UnrealLiveLink_Metadata *metadata, const struct UnrealLiveLink_PropertyValues *propValues)
{
	MockBegin("UpdateBasicFrame", subjectName);
	if (MockLog)
	{
		MockFrameCommon(worldTime, metadata, propValues);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_SetAnimationStructure(const char *subjectName, const struct UnrealLiveLink_Properties *properties,
	struct UnrealLiveLink_AnimationStatic *structure)
{
	int i;
	MockBegin("SetAnimationStructure", subjectName);
	if (MockLog)
	{
		MockProperties(properties);
		fprintf(MockLog, ",\"bones\":[");
		for (i = 0; structure && i < structure->boneCount; i++)
		{
			fprintf(MockLog, "%s{\"name\":", i ? "," : "");
			MockWriteString(structure->bones[i].name);
			fprintf(MockLog, ",\"parent\":%d}", structure->bones[i].parentIndex);
		}
		fputc(']', MockLog);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_UpdateAnimationFrame(const char *subjectName, const double worldTime,
	const struct UnrealLiveLink_Metadata *metadata, const struct UnrealLiveLink_PropertyValues *propValues,
	const struct UnrealLiveLink_Animation *frame)
{
	int i;
	MockBegin("UpdateAnimationFrame", subjectName);
	if (MockLog)
	{
		MockFrameCommon(worldTime, metadata, propValues);
		fprintf(MockLog, ",\"transform_count\":%d", frame ? frame->transformCount : 0);
		fprintf(MockLog, ",\"transforms\":[");
		for (i = 0; frame && i < frame->transformCount; i++)
		{
			const struct UnrealLiveLink_Transform *t = &frame->transforms[i];
			fprintf(MockLog, "%s{\"r\":[%.9g,%.9g,%.9g,%.9g],\"t\":[%.9g,%.9g,%.9g],\"s\":[%.9g,%.9g,%.9g]}", i ? "," : "",
				t->rotation[0], t->rotation[1], t->rotation[2], t->rotation[3],
				t->translation[0], t->translation[1], t->translation[2],
				t->scale[0], t->scale[1], t->scale[2]);
		}
		fputc(']', MockLog);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_SetTransformStructure(const char *subjectName, const struct UnrealLiveLink_Properties *properties)
{
	MockBegin("SetTransformStructure", subjectName);
	if (MockLog)
	{
		MockProperties(properties);
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_UpdateTransformFrame(const char *subjectName, const double worldTime,
	const struct UnrealLiveLink_Metadata *metadata, const struct UnrealLiveLink_PropertyValues *propValues,
	const struct UnrealLiveLink_Transform *frame)
{
	MockBegin("UpdateTransformFrame", subjectName);
	if (MockLog)
	{
		MockFrameCommon(worldTime, metadata, propValues);
		if (frame)
		{
			MockTransform("transform", frame);
		}
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_SetCameraStructure(const char *subjectName, const struct UnrealLiveLink_Properties *properties,
	struct UnrealLiveLink_CameraStatic *structure)
{
	MockBegin("SetCameraStructure", subjectName);
	if (MockLog)
	{
		MockProperties(properties);
		if (structure)
		{
			fprintf(MockLog, ",\"static\":{\"fov\":%d,\"aspect\":%d,\"focal_length\":%d,\"projection\":%d,"
				"\"film_back\":[%.9g,%.9g],\"aperture\":%d,\"focus_distance\":%d}",
				structure->isFieldOfViewSupported, structure->isAspectRatioSupported, structure->isFocalLengthSupported,
				structure->isProjectionModeSupported, structure->filmBackWidth, structure->filmBackHeight,
				structure->isApertureSupported, structure->isFocusDistanceSupported);
		}
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_UpdateCameraFrame(const char *subjectName, const double worldTime,
	const struct UnrealLiveLink_Metadata *metadata, const struct UnrealLiveLink_PropertyValues *propValues,
	const struct UnrealLiveLink_Camera *frame)
{
	MockBegin("UpdateCameraFrame", subjectName);
	if (MockLog)
	{
		MockFrameCommon(worldTime, metadata, propValues);
		if (frame)
		{
			MockTransform("transform", &frame->transform);
			fprintf(MockLog, ",\"fov\":%.9g,\"aspect\":%.9g,\"focal_length\":%.9g,\"aperture\":%.9g,\"focus_distance\":%.9g,"
				"\"perspective\":%d", frame->fieldOfView, frame->aspectRatio, frame->focalLength, frame->aperture,
				frame->focusDistance, frame->isPerspective);
		}
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_SetLightStructure(const char *subjectName, const struct UnrealLiveLink_Properties *properties,
	struct UnrealLiveLink_LightStatic *structure)
{
	MockBegin("SetLightStructure", subjectName);
	if (MockLog)
	{
		MockProperties(properties);
		if (structure)
		{
			fprintf(MockLog, ",\"static\":{\"temperature\":%d,\"intensity\":%d,\"color\":%d,\"inner_cone\":%d,"
				"\"outer_cone\":%d,\"attenuation\":%d,\"source_length\":%d,\"source_radius\":%d,\"soft_source_radius\":%d}",
				structure->isTemperatureSupported, structure->isIntensitySupported, structure->isLightColorSupported,
				structure->isInnerConeAngleSupported, structure->isOuterConeAngleSupported,
				structure->isAttenuationRadiusSupported, structure->isSourceLengthSupported,
				structure->isSourceRadiusSupported, structure->isSoftSourceRadiusSupported);
		}
	}
	MockEnd();
}

MOCK_API void UnrealLiveLink_UpdateLightFrame(const char *subjectName, const double worldTime,
	const struct UnrealLiveLink_Metadata *metadata, const struct UnrealLiveLink_PropertyValues *propValues,
	const struct UnrealLiveLink_Light *frame)
{
	MockBegin("UpdateLightFrame", subjectName);
	if (MockLog)
	{
		MockFrameCommon(worldTime, metadata, propValues);
		if (frame)
		{
			MockTransform("transform", &frame->transform);
			fprintf(MockLog, ",\"temperature\":%.9g,\"intensity\":%.9g,\"color\":[%d,%d,%d],\"inner_cone\":%.9g,"
				"\"outer_cone\":%.9g,\"attenuation\":%.9g,\"source_radius\":%.9g,\"soft_source_radius\":%.9g,\"source_length\":%.9g",
				frame->temperature, frame->intensity, frame->lightColor[0], frame->lightColor[1], frame->lightColor[2],
				frame->innerConeAngle, frame->outerConeAngle, frame->attenuationRadius, frame->sourceRadius,
				frame->softSourceRadius, frame->sourceLength);
		}
	}
	MockEnd();
}
