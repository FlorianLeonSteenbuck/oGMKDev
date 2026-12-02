/* The glue between the two controls and the RPython library of the backend.

   backend_glue_register() starts the RPython runtime once and registers "todo.scan" and the service calls with the call
   control. A call runs ogm_todo_scan or ogm_service (translated from backend.py). ogm_service answers with the status on its
   first line and then one line per event, "event<TAB>payload": the glue emits those events on the event control, during the
   call, and returns the status as the answer. The answer of the RPython runtime is a C string; the glue keeps it until the
   next call frees it. ctl_call copies the answer after the handler returns. A listener must not call the backend from inside
   an emit: that call would free the answer still being returned (README, limits). The GUI's listeners only schedule work. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ctl_call.h"
#include "ctl_event.h"

extern char *ogm_todo_scan(char *text);  /* exported by libtarget_lib-c.so */
extern char *ogm_service(char *operation, char *text);  /* exported by libtarget_lib-c.so */
extern void rpython_startup_code(void);  /* the RPython runtime, started once */

static char *last_answer = NULL;
static int started = 0;

static void start_runtime(void)
{
  if (!started) {
    rpython_startup_code();
    started = 1;
  }
}

static int count_hits(const char *answer)
{
  int hits = 0;
  const char *p;

  if (answer[0] == '\0')
    return 0;
  hits = 1;
  for (p = answer; *p != '\0'; p++) {
    if (*p == '\n')
      hits++;
  }
  return hits;
}

static const char *todo_scan_handler(const char *argument)
{
  char payload[32];
  char *answer;

  answer = ogm_todo_scan((char *)argument);
  if (answer == NULL)
    return NULL;
  free(last_answer);
  last_answer = answer;
  snprintf(payload, sizeof payload, "%d", count_hits(answer));
  ctl_emit("scan.done", payload);
  return answer;
}

/* A service call: the status line is the answer; each event line is emitted on the event control, in this call. */
static const char *service_answer(const char *operation, const char *argument)
{
  char *answer;
  char *line;
  char *end;
  char *tab;

  answer = ogm_service((char *)operation, (char *)argument);
  if (answer == NULL)
    return NULL;
  free(last_answer);
  last_answer = answer;
  line = strchr(answer, '\n');
  if (line == NULL)
    return answer;
  *line = '\0';  /* the status ends here: the answer is the first line */
  line++;
  while (*line != '\0') {
    end = strchr(line, '\n');
    if (end != NULL)
      *end = '\0';
    tab = strchr(line, '\t');
    if (tab != NULL) {
      *tab = '\0';
      ctl_emit(line, tab + 1);
    }
    if (end == NULL)
      break;
    line = end + 1;
  }
  return answer;
}

static const char *service_register_handler(const char *argument)
{
  return service_answer("register", argument);
}

static const char *service_request_handler(const char *argument)
{
  return service_answer("request", argument);
}

static const char *service_step_handler(const char *argument)
{
  return service_answer("step", argument);
}

static const char *service_cancel_handler(const char *argument)
{
  return service_answer("cancel", argument);
}

static const char *service_shutdown_handler(const char *argument)
{
  return service_answer("shutdown", argument);
}

int backend_glue_register(void)
{
  int status;

  start_runtime();
  status = ctl_register("todo.scan", todo_scan_handler);
  if (status == 0)
    status = ctl_register("service.register", service_register_handler);
  if (status == 0)
    status = ctl_register("service.request", service_request_handler);
  if (status == 0)
    status = ctl_register("service.step", service_step_handler);
  if (status == 0)
    status = ctl_register("service.cancel", service_cancel_handler);
  if (status == 0)
    status = ctl_register("service.shutdown", service_shutdown_handler);
  return status;
}
