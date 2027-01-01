#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct STCallback {
    void *context;
    double (*call)(void *,double,double);
    void (*stringCall)(void *,const char *,int);
    void (*drop)(void *);
} STCallback;
int st_known_class(const char *name);
void *st_class_object(const char *name);
int st_method_exists(void *target,const char *name);
typedef struct STInvocationArgument {
    const void *value;
    unsigned long count;
    int kind;
} STInvocationArgument;
int st_method_invoke(void *target,const char *selector,const STInvocationArgument *args,
                     unsigned long count,void *output,unsigned long capacity,int object);
int st_object_factory(const char *name, const char *method);
void *st_call_object_factory(const char *name, const char *method, void *peer, const char *text);
void *st_create(const char *className);
void st_release(void *handle);
void *st_view_layer(void *handle);
void st_view_geometry(void *handle, double *fields, int write);
void st_layer_geometry(void *handle, double *fields, int write);
int st_send(void *handle, const char *selector);
int st_set(void *handle, const char *key, const char *json);
char *st_get(void *handle, const char *key);
char *st_tree(void *handle);
int st_tap(void *handle, double x, double y);
void st_free(char *result);
void *st_json_dictionary(const char *json);
#ifdef __cplusplus
}
#endif