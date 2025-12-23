import * as grpc from '@grpc/grpc-js';
import * as protoLoader from '@grpc/proto-loader';
import * as path from 'path';
import dotenv from 'dotenv';

dotenv.config();

const PROTO_PATH = process.env.PROTO_PATH || path.resolve(__dirname, '../../proto/ranking.proto');

const packageDefinition = protoLoader.loadSync(PROTO_PATH, {
    keepCase: true,
    longs: String,
    enums: String,
    defaults: true,
    oneofs: true
});

const protoDescriptor = grpc.loadPackageDefinition(packageDefinition) as any;
const rankingService = protoDescriptor.ranking.RankingService;

const GRPC_HOST = process.env.GRPC_HOST || 'localhost';
const GRPC_PORT = process.env.GRPC_PORT || '50051';

export const client = new rankingService(
    `${GRPC_HOST}:${GRPC_PORT}`,
    grpc.credentials.createInsecure()
);

console.log(`gRPC Client connected to ${GRPC_HOST}:${GRPC_PORT}`);
