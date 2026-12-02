/* ctl_call: the control for calls from the GUI to the backend.

   The backend registers named functions. The GUI calls one by name with a text argument and gets a text answer back.
   Text is UTF-8 and NUL-terminated. A handler returns its answer in memory that stays valid until the handler returns
   (ctl_call copies it), or NULL when the call fails. ctl_call returns a copy that the caller frees with ctl_free.

   A handler may call ctl_emit (see ctl_event.h) while it runs. */
#ifndef CTL_CALL_H
#define CTL_CALL_H

typedef const char *(*ctl_handler)(const char *argument);

/* 0 when the name was registered; 1 when the name is taken or the table is full. */
int ctl_register(const char *name, ctl_handler handler);

/* The answer of the handler for name; NULL when no handler has the name or the handler failed. Free it with ctl_free. */
char *ctl_call(const char *name, const char *argument);

void ctl_free(char *text);

#endif
