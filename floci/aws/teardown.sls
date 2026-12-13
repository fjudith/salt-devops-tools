# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import floci with context %}

floci-binary:
  file.absent:
    - name: /usr/local/floci

floci:
  file.absent:
    - name: /usr/local/bin/floci-aws
