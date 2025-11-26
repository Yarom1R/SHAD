from queue import Queue
from abc import ABC, abstractmethod
from typing import Generator, Any


class SystemCall(ABC):
    """SystemCall yielded by Task to handle with Scheduler"""

    @abstractmethod
    def handle(self, scheduler: 'Scheduler', task: 'Task') -> bool:
        """
        :param scheduler: link to scheduler to manipulate with active tasks
        :param task: task which requested the system call
        :return: an indication that the task must be scheduled again
        """
        ...


Coroutine = Generator[SystemCall | None, Any, None]


class Task:
    def __init__(self, task_id: int, target: Coroutine) -> None:
        """
        :param task_id: id of the task
        :param target: coroutine to run. Coroutine can produce system calls.
        System calls are being executed by scheduler and the result sends back to coroutine.
        """
        self.task_id = task_id
        self.target = target
        self._syscall_result: Any = None

    def set_syscall_result(self, result: Any) -> None:
        """
        Saves result of the last system call
        """
        self._syscall_result = result

    def step(self) -> SystemCall | None:
        """
        Performs one step of coroutine, i.e. sends result of last system call
        to coroutine (generator), gets yielded value and returns it.
        Raises StopIteration when coroutine finishes.
        """
        try:
            yielded = self.target.send(self._syscall_result)
            self._syscall_result = None
            return yielded
        except StopIteration:
            raise


class Scheduler:
    """Scheduler to manipulate with tasks"""

    def __init__(self) -> None:
        self.task_id = 0
        self.task_queue: Queue[Task] = Queue()
        self.task_map: dict[int, Task] = {}
        self.wait_map: dict[int, list[Task]] = {}

    def _schedule_task(self, task: Task) -> None:
        """
        Add task into task queue
        :param task: task to schedule for execution
        """
        if task.task_id in self.task_map:
            self.task_queue.put(task)

    def new(self, target: Coroutine) -> int:
        """
        Create and schedule new task
        :param target: coroutine to wrap in task
        :return: id of newly created task
        """
        self.task_id += 1
        tid = self.task_id
        task = Task(tid, target)
        self.task_map[tid] = task
        self._schedule_task(task)
        return tid

    def exit_task(self, task_id: int) -> bool:
        """
        PRIVATE API: can be used only from scheduler itself or system calls
        Hint: do not forget to reschedule waiting tasks
        :param task_id: task to remove from scheduler
        :return: true if task id is valid
        """
        if task_id not in self.task_map:
            return False

        task = self.task_map[task_id]
        try:
            task.target.close()
        except Exception:
            pass

        del self.task_map[task_id]

        waiting = self.wait_map.pop(task_id, [])
        for t in waiting:
            if t.task_id in self.task_map:
                self._schedule_task(t)

        return True

    def wait_task(self, task_id: int, wait_id: int) -> bool:
        """
        PRIVATE API: can be used only from scheduler itself or system calls
        :param task_id: task to hold on until another task is finished
        :param wait_id: id of the other task to wait for
        :return: true if task and wait ids are valid task ids
        """
        if task_id not in self.task_map:
            return False
        if wait_id not in self.task_map:
            return False

        self.wait_map.setdefault(wait_id, []).append(self.task_map[task_id])
        return True

    def run(self, ticks: int | None = None) -> None:
        """
        Executes tasks consequently, gets yielded system calls,
        handles them and reschedules task if needed
        :param ticks: number of iterations (task steps), infinite if not passed
        """
        while True:
            if not self.task_map:
                return

            if ticks is not None and ticks <= 0:
                return

            if self.task_queue.empty():
                return

            task: Task = self.task_queue.get()

            if task.task_id not in self.task_map:
                continue

            try:
                yielded = task.step()
            except StopIteration:
                if ticks == 1:
                    raise StopIteration

                self.exit_task(task.task_id)
                if ticks is not None:
                    ticks -= 1
                continue

            reschedule = True
            if isinstance(yielded, SystemCall):
                reschedule = yielded.handle(self, task)

            if reschedule and task.task_id in self.task_map:
                self._schedule_task(task)

            if ticks is not None:
                ticks -= 1

    def empty(self) -> bool:
        """Checks if there are some scheduled tasks"""
        return not bool(self.task_map)


class GetTid(SystemCall):
    """System call to get current task id"""

    def handle(self, scheduler: Scheduler, task: Task) -> bool:
        task.set_syscall_result(task.task_id)
        return True


class NewTask(SystemCall):
    """System call to create new task from target coroutine"""

    def __init__(self, target: Coroutine) -> None:
        self.target = target

    def handle(self, scheduler: Scheduler, task: Task) -> bool:
        new_id = scheduler.new(self.target)
        task.set_syscall_result(new_id)
        return True


class KillTask(SystemCall):
    def __init__(self, task_id: int) -> None:
        self.task_id = task_id

    def handle(self, scheduler: Scheduler, task: Task) -> bool:
        result = scheduler.exit_task(self.task_id)
        task.set_syscall_result(result)

        return self.task_id != task.task_id


class WaitTask(SystemCall):
    """System call to wait task with particular task id"""

    def __init__(self, task_id: int) -> None:
        self.task_id = task_id

    def handle(self, scheduler: Scheduler, task: Task) -> bool:
        ok = scheduler.wait_task(task.task_id, self.task_id)
        task.set_syscall_result(ok)

        return not ok
