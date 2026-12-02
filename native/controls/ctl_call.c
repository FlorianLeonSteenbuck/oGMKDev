#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#include "ctl_call.h"

#define CTL_CALL_MAX 128

struct ctl_entry {
  char *name;
  ctl_handler handler;
};

static struct ctl_entry entries[CTL_CALL_MAX];
static int entry_count = 0;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

int ctl_register(const char *name, ctl_handler handler)
{
  int result = 1;
  int taken = 0;
  int i;

  if (name == NULL || handler == NULL)
    return 1;
  pthread_mutex_lock(&lock);
  for (i = 0; i < entry_count; i++) {
    if (strcmp(entries[i].name, name) == 0)
      taken = 1;
  }
  if (!taken && entry_count < CTL_CALL_MAX) {
    entries[entry_count].name = strdup(name);
    if (entries[entry_count].name != NULL) {
      entries[entry_count].handler = handler;
      entry_count++;
      result = 0;
    }
  }
  pthread_mutex_unlock(&lock);
  return result;
}

char *ctl_call(const char *name, const char *argument)
{
  ctl_handler handler = NULL;
  const char *answer;
  int i;

  if (name == NULL)
    return NULL;
  pthread_mutex_lock(&lock);
  for (i = 0; i < entry_count && handler == NULL; i++) {
    if (strcmp(entries[i].name, name) == 0)
      handler = entries[i].handler;
  }
  pthread_mutex_unlock(&lock);
  if (handler == NULL)
    return NULL;

  /* the handler runs without the lock: it may call ctl_call or ctl_emit itself */
  answer = handler(argument != NULL ? argument : "");
  if (answer == NULL)
    return NULL;
  return strdup(answer);
}

void ctl_free(char *text)
{
  free(text);
}
