// Elaboration checks only. Synthesis links the ICS55 v2 libraries.
(* blackbox *) module CKGTX1_9TLVT(output wire Q, input wire CK, E, TE); endmodule
(* blackbox *) module POSCX(input wire XIN, output wire XOUT, XC, input wire E); endmodule
(* blackbox *) module PDISDU(
  input wire PAD, PU, PD, output wire C, input wire IE, ST
); endmodule
(* blackbox *) module PDBSDU(
  inout wire PAD, input wire OE, PU, PD, A, S0, S1, S2, output wire C, input wire IE, ST
); endmodule
