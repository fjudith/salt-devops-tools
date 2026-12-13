# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import cosign with context %}

cosign-binary:
  file.absent:
    - name: /usr/local/cosign/{{ cosign.version }}

cosign:
  file.absent:
    - name: /usr/local/bin/cosign

cosign-completion:
  file.absent:
    - name: /etc/bash_completion.d/cosign
