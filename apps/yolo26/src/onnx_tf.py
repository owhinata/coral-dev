"""Minimal ONNX -> TensorFlow translation for the conv-only segments of model.py.

onnx2tf keeps some tensors channels-first and inserts TRANSPOSE around concatenations, which
Edge TPU Compiler 14.1 does not map. Here every 4-D tensor is channels-last from the inputs on,
so the result contains no transpose at all. Supported: Conv, Sigmoid, Mul, Add, Max, Clip, Concat,
MaxPool (stride 1) and Resize (nearest, x2).
"""
import onnx
import tensorflow as tf
from onnx import numpy_helper


def build(path):
    """Returns (function over NHWC inputs returning the list of NHWC outputs, input names, NHWC input shapes)."""
    g = onnx.load(path).graph
    const = {i.name: numpy_helper.to_array(i) for i in g.initializer}
    for n in g.node:
        if n.op_type == 'Constant':
            const[n.output[0]] = numpy_helper.to_array(n.attribute[0].t)
    inputs = [i for i in g.input if i.name not in const]
    names = [i.name for i in inputs]
    shapes = [[d.dim_value for d in i.type.tensor_type.shape.dim] for i in inputs]
    shapes = [[s[0], s[2], s[3], s[1]] for s in shapes]

    def val(env, name):
        if name in env:
            return env[name]
        c = const[name]
        return tf.constant(c.transpose(0, 2, 3, 1) if c.ndim == 4 else c)

    def fn(*args):
        env = dict(zip(names, args))
        for n in g.node:
            a = {x.name: onnx.helper.get_attribute_value(x) for x in n.attribute}
            t = n.op_type
            if t == 'Constant':
                continue
            x = val(env, n.input[0])
            if t == 'Conv':
                w = const[n.input[1]]
                p, s = a['pads'], a['strides']
                assert p[0] == p[2] and p[1] == p[3] and a.get('dilations', [1, 1]) == [1, 1]
                if p[0] or p[1]:
                    x = tf.pad(x, [[0, 0], [p[0], p[0]], [p[1], p[1]], [0, 0]])
                if a['group'] == 1:
                    y = tf.nn.conv2d(x, w.transpose(2, 3, 1, 0), s, 'VALID')
                else:
                    assert a['group'] == w.shape[0] and w.shape[1] == 1      # depthwise only
                    y = tf.nn.depthwise_conv2d(x, w.transpose(2, 3, 0, 1), [1, s[0], s[1], 1], 'VALID')
                if len(n.input) > 2:
                    y = tf.nn.bias_add(y, const[n.input[2]])
            elif t == 'Sigmoid':
                y = tf.sigmoid(x)
            elif t == 'Mul':
                y = x * val(env, n.input[1])
            elif t == 'Add':
                y = x + val(env, n.input[1])
            elif t == 'Max':
                y = tf.maximum(x, val(env, n.input[1]))
            elif t == 'Clip':
                y = x
                if len(n.input) > 1 and n.input[1]:
                    y = tf.maximum(y, float(const[n.input[1]]))
                if len(n.input) > 2 and n.input[2]:
                    y = tf.minimum(y, float(const[n.input[2]]))
            elif t == 'Concat':
                assert a['axis'] == 1
                y = tf.concat([val(env, i) for i in n.input], 3)
            elif t == 'MaxPool':
                k, p = a['kernel_shape'], a['pads']
                assert a['strides'] == [1, 1] and p[0] == k[0] // 2 and p[1] == k[1] // 2
                y = tf.nn.max_pool2d(x, k, 1, 'SAME')
            elif t == 'Resize':
                assert a['mode'] == b'nearest' and list(const[n.input[2]]) == [1, 1, 2, 2]
                # The v1 op: the compiler rejects the op version that tf.image.resize produces.
                y = tf.compat.v1.image.resize_nearest_neighbor(
                    x, [x.shape[1] * 2, x.shape[2] * 2], align_corners=False, half_pixel_centers=False)
            else:
                raise NotImplementedError(t)
            env[n.output[0]] = y
        return [env[o.name] for o in g.output]
    return fn, names, shapes
