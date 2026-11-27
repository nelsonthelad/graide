from importlib.metadata import metadata

import cv2
import numpy as np
import torch
from sklearn.tree import DecisionTreeClassifier
from torchvision.ops import nms

import graide


def test_installed_package_is_importable():
    assert graide.__name__ == metadata("graide")["Name"]


def test_opencv_numpy_and_scikit_learn_on_synthetic_images():
    image = np.array([[[0, 0, 0]], [[255, 255, 255]]], dtype=np.uint8)
    intensity = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    np.testing.assert_array_equal(intensity, [[0], [255]])

    classifier = DecisionTreeClassifier(random_state=0).fit(intensity, [0, 1])
    np.testing.assert_array_equal(classifier.predict([[10], [240]]), [0, 1])


def test_torchvision_native_operator_runs_on_cpu():
    coordinates = np.array([[0, 0, 10, 10], [0, 0, 10, 10]], dtype=np.float32)
    boxes = torch.from_numpy(coordinates)
    scores = torch.tensor([0.9, 0.8], device="cpu")

    assert nms(boxes, scores, iou_threshold=0.5).tolist() == [0]
