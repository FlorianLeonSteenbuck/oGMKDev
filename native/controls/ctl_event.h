/* ctl_event: the control for events from the backend to the GUI.

   A GUI listens to one event name with a listener. The backend emits events with a text payload. ctl_emit calls the
   listeners on the thread that emits: a GUI that touches its widgets must hand the event over to its own thread first
   (GLib.idle_add in the GTK GUI). Listeners stay registered for the life of the process. */
#ifndef CTL_EVENT_H
#define CTL_EVENT_H

typedef void (*ctl_listener)(const char *event, const char *payload);

/* 0 when the listener was added; 1 when the table is full or the arguments are missing. */
int ctl_listen(const char *event, ctl_listener listener);

void ctl_emit(const char *event, const char *payload);

#endif
