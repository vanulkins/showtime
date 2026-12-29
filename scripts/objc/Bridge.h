#pragma once
#ifdef __cplusplus
extern "C" {
#endif
void *st_create(const char *className);
void st_release(void *handle);
int st_send(void *handle, const char *selector);
int st_set(void *handle, const char *key, const char *json);
char *st_get(void *handle, const char *key);
char *st_tree(void *handle);
int st_tap(void *handle, double x, double y);
void st_free(char *result);
#ifdef __cplusplus
}
#endif
