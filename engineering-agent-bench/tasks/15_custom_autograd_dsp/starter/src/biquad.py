import torch

class IIRFilter(torch.autograd.Function):
 @staticmethod
 def forward(ctx, signal, coefficient):
  output=torch.empty_like(signal); previous=torch.zeros((),dtype=signal.dtype,device=signal.device)
  for index in range(signal.numel()): previous=signal[index]+coefficient*previous; output[index]=previous
  ctx.save_for_backward(output,coefficient); return output
 @staticmethod
 def backward(ctx, grad_output):
  output,coefficient=ctx.saved_tensors
  return grad_output, (grad_output*output).sum()

def iir_filter(signal, coefficient): return IIRFilter.apply(signal, coefficient)
