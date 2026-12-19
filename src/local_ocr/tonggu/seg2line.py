# Copied from TongGuOCR (https://github.com/jzzh2004/TongGuOCR), tongguocr/layout/connect/connector.py.
# Apache License 2.0. Changed: only the part that turns a mask into a line outline was kept.
"""Turn the mask of one line into its outline."""

import cv2
import numpy as np


class Seg2Line:
    side_point_num = 8
    cort_seg_num = 8
    no_rect_min_size = 128
    seg_area_padding = 16

    def seg2bbox(self, poly, crop, h, w):
        poly = np.intp(poly.reshape(-1, 2))
        minx, maxx = (
            np.min(poly[:, 0]) - self.seg_area_padding,
            np.max(poly[:, 0]) + self.seg_area_padding,
        )
        miny, maxy = (
            np.min(poly[:, 1]) - self.seg_area_padding,
            np.max(poly[:, 1]) + self.seg_area_padding,
        )
        minx, miny = max(minx, 0), max(miny, 0)
        maxx, maxy = min(maxx, w), min(maxy, h)
        seg = crop(minx, miny, maxx, maxy).astype(np.uint8) * 255
        contours, _ = cv2.findContours(seg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        max_area_index = 0
        max_area = 0
        for i in range(len(contours)):
            area = cv2.contourArea(contours[i])
            if area > max_area:
                max_area = area
                max_area_index = i
        points = contours[max_area_index][:, 0, :]
        points[:, 0] += minx
        points[:, 1] += miny
        minx, maxx = np.min(points[:, 0]), np.max(points[:, 0]) + 1
        miny, maxy = np.min(points[:, 1]), np.max(points[:, 1]) + 1
        if maxx - minx < self.no_rect_min_size and maxy - miny < self.no_rect_min_size:
            return self.get_minarea_rect_bbox(points)
        grid_ys = np.intp(np.linspace(miny, maxy, self.side_point_num, endpoint=False))
        leftside_points = []
        rightside_points = []
        for grid_y in grid_ys:
            y_indices = np.where(points[:, 1] == grid_y)[0]
            y_xs = np.sort(points[y_indices, 0])
            if len(y_xs) < 2:
                continue
            else:
                leftside_points.append([y_xs[0], grid_y])
                rightside_points.append([y_xs[-1], grid_y])
        if len(leftside_points) == 0:
            return self.get_minarea_rect_bbox(points)
        # cut_num_a = 1
        # cut_num_b = 2
        cut_num_a = int(self.side_point_num / self.cort_seg_num * 1.0)
        cut_num_b = int(self.side_point_num / self.cort_seg_num * 2.0)
        leftside_points = np.array(leftside_points)
        rightside_points = np.array(rightside_points)
        top_vector_left = leftside_points[cut_num_b] - leftside_points[cut_num_a]
        top_vector_right = rightside_points[cut_num_b] - rightside_points[cut_num_a]
        top_vector = top_vector_left / np.linalg.norm(
            top_vector_left
        ) + top_vector_right / np.linalg.norm(top_vector_right)
        if (top_vector == 0).any():
            lt_point = np.array([[leftside_points[cut_num_a, 0], miny]])
            rt_point = np.array([[rightside_points[cut_num_a, 0], miny]])
        else:
            top_slope = top_vector[1] / top_vector[0]
            if top_slope == 0:
                lt_point = np.array([[minx, leftside_points[cut_num_a, 1]]])
                rt_point = np.array([[minx, rightside_points[cut_num_a, 1]]])
            else:
                top_left_y, top_right_y = self.get_top_vertex_y(
                    miny, top_slope, rightside_points[cut_num_a, 0] - leftside_points[cut_num_a, 0]
                )
                lt_point = np.array(
                    [
                        [
                            (top_left_y - leftside_points[cut_num_a, 1]) / top_slope
                            + leftside_points[cut_num_a, 0],
                            top_left_y,
                        ]
                    ]
                )
                rt_point = np.array(
                    [
                        [
                            (top_right_y - rightside_points[cut_num_a, 1]) / top_slope
                            + rightside_points[cut_num_a, 0],
                            top_right_y,
                        ]
                    ]
                )
        bottom_vector_left = leftside_points[-cut_num_b] - leftside_points[-cut_num_a]
        bottom_vector_right = rightside_points[-cut_num_b] - rightside_points[-cut_num_a]
        bottom_vector = bottom_vector_left / np.linalg.norm(
            bottom_vector_left
        ) + bottom_vector_right / np.linalg.norm(bottom_vector_right)
        if (bottom_vector == 0).any():
            lb_point = np.array([[leftside_points[-cut_num_a, 0], maxy]])
            rb_point = np.array([[rightside_points[-cut_num_a, 0], maxy]])
        else:
            bottom_slope = bottom_vector[1] / bottom_vector[0]
            if bottom_slope == 0:
                lb_point = np.array([[maxx, leftside_points[-cut_num_a, 1]]])
                rb_point = np.array([[maxx, rightside_points[-cut_num_a, 1]]])
            else:
                bottom_left_y, bottom_right_y = self.get_top_vertex_y(
                    maxy,
                    bottom_slope,
                    rightside_points[-cut_num_a, 0] - leftside_points[-cut_num_a, 0],
                )
                lb_point = np.array(
                    [
                        [
                            (bottom_left_y - leftside_points[-cut_num_a, 1]) / bottom_slope
                            + leftside_points[-cut_num_a, 0],
                            bottom_left_y,
                        ]
                    ]
                )
                rb_point = np.array(
                    [
                        [
                            (bottom_right_y - rightside_points[-cut_num_a, 1]) / bottom_slope
                            + rightside_points[-cut_num_a, 0],
                            bottom_right_y,
                        ]
                    ]
                )
        leftside_points_interped = leftside_points[cut_num_a:-cut_num_a]
        leftside_points_interped = leftside_points_interped[
            np.intp(
                np.linspace(
                    0,
                    leftside_points_interped.shape[0] - 1,
                    min(self.side_point_num - 2, leftside_points_interped.shape[0]),
                )
            )
        ]
        rightside_points_interped = rightside_points[cut_num_a:-cut_num_a]
        rightside_points_interped = rightside_points_interped[
            np.intp(
                np.linspace(
                    0,
                    rightside_points_interped.shape[0] - 1,
                    min(self.side_point_num - 2, rightside_points_interped.shape[0]),
                )
            )
        ]
        leftside_points_new = np.intp(
            np.concatenate([lb_point, leftside_points_interped[::-1], lt_point], axis=0)
        )
        rightside_points_new = np.intp(
            np.concatenate([rt_point, rightside_points_interped, rb_point], axis=0)
        )
        leftside_points_new[:, 0] = np.clip(leftside_points_new[:, 0], a_min=0, a_max=w - 1)
        leftside_points_new[:, 1] = np.clip(leftside_points_new[:, 1], a_min=0, a_max=h - 1)
        rightside_points_new[:, 0] = np.clip(rightside_points_new[:, 0], a_min=0, a_max=w - 1)
        rightside_points_new[:, 1] = np.clip(rightside_points_new[:, 1], a_min=0, a_max=h - 1)
        return leftside_points_new, rightside_points_new

    def get_minarea_rect_bbox(self, points):
        minx, maxx = np.min(points[:, 0]), np.max(points[:, 0])
        miny, maxy = np.min(points[:, 1]), np.max(points[:, 1])
        rect = cv2.minAreaRect(points)
        box = np.intp(cv2.boxPoints(rect))
        lt_point_index = np.argmin(np.linalg.norm(box - np.array([[minx, miny]]), axis=1))
        points = np.concatenate([box[lt_point_index:], box[:lt_point_index]], axis=0)
        leftside_points = np.array([points[3], points[0]])
        rightside_points = np.array([points[1], points[2]])
        return leftside_points, rightside_points

    def get_top_vertex_y(self, boundary_y, slope, x_width):
        theta = np.arctan(slope)
        if theta < 0:
            theta = -theta
        right_y = boundary_y
        left_y = boundary_y + x_width * np.cos(theta) * np.sin(theta)
        if slope < 0:
            left_y, right_y = right_y, left_y
        return left_y, right_y
