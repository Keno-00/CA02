from __future__ import annotations

import random
from typing import Iterator

from .events import SortEvent


class SortingAlgorithm:
    name: str = "algorithm"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        raise NotImplementedError


def _compare(name: str, i: int, j: int) -> SortEvent:
    return SortEvent(algorithm=name, kind="compare", indices=(i, j))


def _swap(name: str, i: int, j: int, values: list[int]) -> SortEvent:
    values[i], values[j] = values[j], values[i]
    return SortEvent(algorithm=name, kind="swap", indices=(i, j), values=(values[i], values[j]))


def _overwrite(name: str, index: int, value: int, values: list[int]) -> SortEvent:
    values[index] = value
    return SortEvent(algorithm=name, kind="overwrite", indices=(index,), values=(value,))


def _flip_prefix(name: str, values: list[int], end: int) -> Iterator[SortEvent]:
    left = 0
    right = end
    while left < right:
        yield _swap(name, left, right, values)
        left += 1
        right -= 1


class BubbleSort(SortingAlgorithm):
    name = "bubble"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        n = len(values)
        for end in range(n - 1, 0, -1):
            swapped = False
            for index in range(end):
                yield _compare(self.name, index, index + 1)
                if values[index] > values[index + 1]:
                    yield _swap(self.name, index, index + 1, values)
                    swapped = True
            if not swapped:
                break
        yield SortEvent(algorithm=self.name, kind="done")


class CocktailSort(SortingAlgorithm):
    name = "cocktail"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        start = 0
        end = len(values) - 1
        swapped = True
        while swapped and start < end:
            swapped = False
            for index in range(start, end):
                yield _compare(self.name, index, index + 1)
                if values[index] > values[index + 1]:
                    yield _swap(self.name, index, index + 1, values)
                    swapped = True
            if not swapped:
                break
            swapped = False
            end -= 1
            for index in range(end, start, -1):
                yield _compare(self.name, index - 1, index)
                if values[index - 1] > values[index]:
                    yield _swap(self.name, index - 1, index, values)
                    swapped = True
            start += 1
        yield SortEvent(algorithm=self.name, kind="done")


class GnomeSort(SortingAlgorithm):
    name = "gnome"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        index = 1
        while index < len(values):
            yield _compare(self.name, index - 1, index)
            if values[index - 1] <= values[index]:
                index += 1
            else:
                yield _swap(self.name, index - 1, index, values)
                index -= 1
                if index == 0:
                    index = 1
        yield SortEvent(algorithm=self.name, kind="done")


class InsertionSort(SortingAlgorithm):
    name = "insertion"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        for index in range(1, len(values)):
            key = values[index]
            position = index - 1
            while position >= 0:
                yield _compare(self.name, position, position + 1)
                if values[position] <= key:
                    break
                yield _overwrite(self.name, position + 1, values[position], values)
                position -= 1
            yield _overwrite(self.name, position + 1, key, values)
        yield SortEvent(algorithm=self.name, kind="done")


class BinaryInsertionSort(SortingAlgorithm):
    name = "binary_insertion"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        for index in range(1, len(values)):
            key = values[index]
            left = 0
            right = index
            while left < right:
                middle = (left + right) // 2
                yield _compare(self.name, middle, index)
                if values[middle] <= key:
                    left = middle + 1
                else:
                    right = middle

            position = index
            while position > left:
                yield _overwrite(self.name, position, values[position - 1], values)
                position -= 1
            yield _overwrite(self.name, left, key, values)
        yield SortEvent(algorithm=self.name, kind="done")


class SelectionSort(SortingAlgorithm):
    name = "selection"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        for start in range(len(values) - 1):
            min_index = start
            for index in range(start + 1, len(values)):
                yield _compare(self.name, min_index, index)
                if values[index] < values[min_index]:
                    min_index = index
            if min_index != start:
                yield _swap(self.name, start, min_index, values)
        yield SortEvent(algorithm=self.name, kind="done")


class DoubleSelectionSort(SortingAlgorithm):
    name = "double_selection"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        left = 0
        right = len(values) - 1
        while left < right:
            min_index = left
            max_index = left
            for index in range(left + 1, right + 1):
                yield _compare(self.name, min_index, index)
                if values[index] < values[min_index]:
                    min_index = index
                yield _compare(self.name, max_index, index)
                if values[index] > values[max_index]:
                    max_index = index
            if min_index != left:
                yield _swap(self.name, left, min_index, values)
                if max_index == left:
                    max_index = min_index
            if max_index != right:
                yield _swap(self.name, right, max_index, values)
            left += 1
            right -= 1
        yield SortEvent(algorithm=self.name, kind="done")


class MergeSort(SortingAlgorithm):
    name = "merge"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        yield from self._trace(values, 0, len(values) - 1)
        yield SortEvent(algorithm=self.name, kind="done")

    def _trace(self, values: list[int], left: int, right: int) -> Iterator[SortEvent]:
        if left >= right:
            return
        middle = (left + right) // 2
        yield from self._trace(values, left, middle)
        yield from self._trace(values, middle + 1, right)

        left_slice = values[left : middle + 1]
        right_slice = values[middle + 1 : right + 1]
        left_pos = 0
        right_pos = 0
        write_index = left
        while left_pos < len(left_slice) and right_pos < len(right_slice):
            yield _compare(self.name, left + left_pos, middle + 1 + right_pos)
            if left_slice[left_pos] <= right_slice[right_pos]:
                value = left_slice[left_pos]
                left_pos += 1
            else:
                value = right_slice[right_pos]
                right_pos += 1
            yield _overwrite(self.name, write_index, value, values)
            write_index += 1

        while left_pos < len(left_slice):
            value = left_slice[left_pos]
            left_pos += 1
            yield _overwrite(self.name, write_index, value, values)
            write_index += 1

        while right_pos < len(right_slice):
            value = right_slice[right_pos]
            right_pos += 1
            yield _overwrite(self.name, write_index, value, values)
            write_index += 1


class QuickSort(SortingAlgorithm):
    name = "quick"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        yield from self._trace(values, 0, len(values) - 1)
        yield SortEvent(algorithm=self.name, kind="done")

    def _trace(self, values: list[int], low: int, high: int) -> Iterator[SortEvent]:
        if low >= high:
            return
        pivot_index = high
        pivot_value = values[pivot_index]
        store_index = low
        for index in range(low, high):
            yield _compare(self.name, index, pivot_index)
            if values[index] < pivot_value:
                if store_index != index:
                    yield _swap(self.name, store_index, index, values)
                store_index += 1
        if store_index != pivot_index:
            yield _swap(self.name, store_index, pivot_index, values)
        yield from self._trace(values, low, store_index - 1)
        yield from self._trace(values, store_index + 1, high)


class HeapSort(SortingAlgorithm):
    name = "heap"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        n = len(values)
        for start in range((n // 2) - 1, -1, -1):
            yield from self._sift_down(values, start, n - 1)
        for end in range(n - 1, 0, -1):
            yield _swap(self.name, 0, end, values)
            yield from self._sift_down(values, 0, end - 1)
        yield SortEvent(algorithm=self.name, kind="done")

    def _sift_down(self, values: list[int], start: int, end: int) -> Iterator[SortEvent]:
        root = start
        while True:
            child = 2 * root + 1
            if child > end:
                break
            if child + 1 <= end:
                yield _compare(self.name, child, child + 1)
                if values[child] < values[child + 1]:
                    child += 1
            yield _compare(self.name, root, child)
            if values[root] < values[child]:
                yield _swap(self.name, root, child, values)
                root = child
            else:
                break


class ShellSort(SortingAlgorithm):
    name = "shell"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        gap = len(values) // 2
        while gap > 0:
            for index in range(gap, len(values)):
                temp = values[index]
                position = index
                while position >= gap:
                    yield _compare(self.name, position - gap, position)
                    if values[position - gap] <= temp:
                        break
                    yield _overwrite(self.name, position, values[position - gap], values)
                    position -= gap
                yield _overwrite(self.name, position, temp, values)
            gap //= 2
        yield SortEvent(algorithm=self.name, kind="done")


class CombSort(SortingAlgorithm):
    name = "comb"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        gap = len(values)
        swapped = True
        while gap > 1 or swapped:
            gap = max(1, int(gap / 1.3))
            swapped = False
            for index in range(0, len(values) - gap):
                yield _compare(self.name, index, index + gap)
                if values[index] > values[index + gap]:
                    yield _swap(self.name, index, index + gap, values)
                    swapped = True
        yield SortEvent(algorithm=self.name, kind="done")


class OddEvenSort(SortingAlgorithm):
    name = "odd_even"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        swapped = True
        while swapped:
            swapped = False
            for start in (0, 1):
                for index in range(start, len(values) - 1, 2):
                    yield _compare(self.name, index, index + 1)
                    if values[index] > values[index + 1]:
                        yield _swap(self.name, index, index + 1, values)
                        swapped = True
        yield SortEvent(algorithm=self.name, kind="done")


class BogoSort(SortingAlgorithm):
    name = "bogo"
    max_attempts = 1000

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        if len(values) < 2:
            yield SortEvent(algorithm=self.name, kind="done")
            return

        seed = sum((index + 1) * value for index, value in enumerate(values))
        rng = random.Random(seed)
        max_attempts = self.max_attempts if len(values) > 8 else max(120, self.max_attempts // 3)

        for _ in range(max_attempts):
            sorted_now = True
            for index in range(len(values) - 1):
                yield _compare(self.name, index, index + 1)
                if values[index] > values[index + 1]:
                    sorted_now = False
            if sorted_now:
                yield SortEvent(algorithm=self.name, kind="done")
                return

            for index in range(len(values) - 1, 0, -1):
                swap_index = rng.randrange(index + 1)
                if swap_index != index:
                    yield _swap(self.name, index, swap_index, values)

        yield SortEvent(algorithm=self.name, kind="gave_up")


class StalinSort(SortingAlgorithm):
    name = "stalin"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        if len(values) < 2:
            yield SortEvent(algorithm=self.name, kind="done")
            return

        last_kept_index = 0
        index = 1
        while index < len(values):
            yield _compare(self.name, last_kept_index, index)
            value = values[index]
            if value >= values[last_kept_index]:
                last_kept_index = index
                index += 1
                continue

            yield SortEvent(algorithm=self.name, kind="purge", indices=(index,), values=(value,))
            del values[index]
        yield SortEvent(algorithm=self.name, kind="done")


class PancakeSort(SortingAlgorithm):
    name = "pancake"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        for current_end in range(len(values) - 1, 0, -1):
            max_index = 0
            for index in range(1, current_end + 1):
                yield _compare(self.name, max_index, index)
                if values[index] > values[max_index]:
                    max_index = index
            if max_index != current_end:
                if max_index > 0:
                    yield from _flip_prefix(self.name, values, max_index)
                yield from _flip_prefix(self.name, values, current_end)
        yield SortEvent(algorithm=self.name, kind="done")


class CountingSort(SortingAlgorithm):
    name = "counting"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        if not values:
            yield SortEvent(algorithm=self.name, kind="done")
            return

        minimum = min(values)
        maximum = max(values)
        counts = [0] * (maximum - minimum + 1)
        for value in values:
            counts[value - minimum] += 1

        write_index = 0
        for offset, count in enumerate(counts):
            value = minimum + offset
            for _ in range(count):
                yield _overwrite(self.name, write_index, value, values)
                write_index += 1
        yield SortEvent(algorithm=self.name, kind="done")


class RadixSort(SortingAlgorithm):
    name = "radix"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        if not values:
            yield SortEvent(algorithm=self.name, kind="done")
            return

        maximum = max(values)
        exponent = 1
        while maximum // exponent > 0:
            output = [0] * len(values)
            counts = [0] * 10
            for value in values:
                counts[(value // exponent) % 10] += 1
            for digit in range(1, 10):
                counts[digit] += counts[digit - 1]
            for index in range(len(values) - 1, -1, -1):
                value = values[index]
                digit = (value // exponent) % 10
                counts[digit] -= 1
                output[counts[digit]] = value

            for index, value in enumerate(output):
                yield _overwrite(self.name, index, value, values)
            exponent *= 10
        yield SortEvent(algorithm=self.name, kind="done")


class BucketSort(SortingAlgorithm):
    name = "bucket"

    def trace(self, values: list[int]) -> Iterator[SortEvent]:
        if not values:
            yield SortEvent(algorithm=self.name, kind="done")
            return

        minimum = min(values)
        maximum = max(values)
        bucket_count = max(1, int(len(values) ** 0.5))
        span = max(1, (maximum - minimum + bucket_count) // bucket_count)
        buckets: list[list[int]] = [[] for _ in range(bucket_count)]

        for value in values:
            bucket_index = min(bucket_count - 1, (value - minimum) // span)
            buckets[bucket_index].append(value)

        write_index = 0
        for bucket in buckets:
            for value in sorted(bucket):
                yield _overwrite(self.name, write_index, value, values)
                write_index += 1
        yield SortEvent(algorithm=self.name, kind="done")


ALGORITHM_REGISTRY: dict[str, type[SortingAlgorithm]] = {
    BubbleSort.name: BubbleSort,
    CocktailSort.name: CocktailSort,
    GnomeSort.name: GnomeSort,
    InsertionSort.name: InsertionSort,
    BinaryInsertionSort.name: BinaryInsertionSort,
    SelectionSort.name: SelectionSort,
    DoubleSelectionSort.name: DoubleSelectionSort,
    MergeSort.name: MergeSort,
    QuickSort.name: QuickSort,
    HeapSort.name: HeapSort,
    ShellSort.name: ShellSort,
    CombSort.name: CombSort,
    OddEvenSort.name: OddEvenSort,
    BogoSort.name: BogoSort,
    StalinSort.name: StalinSort,
    PancakeSort.name: PancakeSort,
    CountingSort.name: CountingSort,
    RadixSort.name: RadixSort,
    BucketSort.name: BucketSort,
}


def build_algorithm(name: str) -> SortingAlgorithm:
    try:
        return ALGORITHM_REGISTRY[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown sorting algorithm: {name}") from exc
