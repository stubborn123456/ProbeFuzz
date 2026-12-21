"""Same native gradebook and data as gradebook.py, with one empty-list guard."""
import win32gui as wg

from gradebook import Gradebook


class FixedGradebook(Gradebook):
    def calculate_average(self):
        if not self.visible:
            wg.SetWindowText(self.result, "No grades to average")
            return
        super().calculate_average()


if __name__ == "__main__":
    FixedGradebook().run()
