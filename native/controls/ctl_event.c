#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#include "ctl_event.h"

#define CTL_EVENT_MAX 256

struct ctl_listening {
  char *event;
  ctl_listener listener;
};

static struct ctl_listening listeners[CTL_EVENT_MAX];
static int listener_count = 0;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

int ctl_listen(const char *event, ctl_listener listener)
{
  int result = 1;

  if (event == NULL || listener == NULL)
    return 1;
  pthread_mutex_lock(&lock);
  if (listener_count < CTL_EVENT_MAX) {
    listeners[listener_count].event = strdup(event);
    if (listeners[listener_count].event != NULL) {
      listeners[listener_count].listener = listener;
      listener_count++;
      result = 0;
    }
  }
  pthread_mutex_unlock(&lock);
  return result;
}

void ctl_emit(const char *event, const char *payload)
{
  struct ctl_listening snapshot[CTL_EVENT_MAX];
  int count = 0;
  int i;

  if (event == NULL)
    return;
  pthread_mutex_lock(&lock);
  for (i = 0; i < listener_count; i++) {
    if (strcmp(listeners[i].event, event) == 0)
      snapshot[count++] = listeners[i];
  }
  pthread_mutex_unlock(&lock);

  /* the listeners run without the lock: one of them may listen or emit itself */
  for (i = 0; i < count; i++)
    snapshot[i].listener(event, payload != NULL ? payload : "");
}
