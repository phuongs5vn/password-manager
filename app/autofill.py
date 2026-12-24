import random
import time

import pyautogui


def perform_autofill(username, password, use_human_typing):
    time.sleep(3) 
    if use_human_typing:
        # Gõ kiểu con người (chậm, có delay)
        for char in username:
            pyautogui.write(char)
            time.sleep(random.uniform(0.02, 0.1))
        pyautogui.press('tab')
        for char in password:
            pyautogui.write(char)
            time.sleep(random.uniform(0.02, 0.1))
    else:
        # Gõ kiểu máy (nhanh nạp tức thì)
        pyautogui.write(username)
        pyautogui.press('tab')
        pyautogui.write(password)
