import java.io.*;
import java.net.*;

public class server {
    public static void main(String[] args) throws Exception {
        ServerSocket server = new ServerSocket(8080);
        Socket socket = server.accept();

        BufferedReader in = new BufferedReader(
            new InputStreamReader(socket.getInputStream())
        );

        String input = in.readLine();

        FileWriter fw = new FileWriter("data.txt", true);
        fw.write(input + "\n");
        fw.close();

        Runtime.getRuntime().exec("python sentiment.py " + input);
        Runtime.getRuntime().exec("process " + input);
    }
}